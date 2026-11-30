"""Back end, part 1: internal instructions -> LLVM IR -> optimised machine code.

LLVM is the engine behind Rust, Swift and Clang. We describe the program in
LLVM's intermediate representation (IR); LLVM optimises it and produces a
native object file (.obj) for this machine.
"""

from __future__ import annotations

from llvmlite import binding as llvm
from llvmlite import ir

from ..kinds import Kind
from ..runtime import F64, I32, I64, PTR, Runtime
from ..translator.instructions import (AskFor, Calculate, Constant, InstructionList, NamedValue, Negate, Operand,
                                      ShowValue, StoreName, Temporary, ToDecimal, ToText)

# How each kind of value is held in the machine.
_MACHINE_TYPE = {Kind.TEXT: PTR, Kind.WHOLE: I64, Kind.DECIMAL: F64}
_SHOW_HELPER = {Kind.TEXT: "alk_show_text", Kind.WHOLE: "alk_show_whole", Kind.DECIMAL: "alk_show_decimal"}
_TEXT_HELPER = {Kind.WHOLE: "alk_whole_to_text", Kind.DECIMAL: "alk_decimal_to_text"}
_ASK_HELPER = {Kind.TEXT: "alk_read_line", Kind.DECIMAL: "alk_read_number"}
# LLVM's instruction for each kind of maths (whole numbers, decimal numbers).
_WHOLE_MATHS = {"plus": "add", "minus": "sub", "times": "mul", "remainder": "srem"}
_DECIMAL_MATHS = {"plus": "fadd", "minus": "fsub", "times": "fmul", "divide": "fdiv", "remainder": "frem"}


class _MainBuilder:
    def __init__(self, module: ir.Module):
        self.rt = Runtime(module)
        self.main = ir.Function(module, ir.FunctionType(I32, []), name="main")
        self.b = ir.IRBuilder(self.main.append_basic_block("start"))
        self.slots: dict[str, ir.AllocaInstr] = {}  # one memory slot per name
        self.temporaries: dict[int, ir.Value] = {}  # answers worked out by earlier steps

    def slot(self, name: str, kind: Kind) -> ir.AllocaInstr:
        if name not in self.slots:
            # Slots go at the very start of main, where LLVM turns them into registers.
            with self.b.goto_entry_block():
                self.b.position_at_start(self.main.entry_basic_block)
                self.slots[name] = self.b.alloca(_MACHINE_TYPE[kind], name=name)
        return self.slots[name]

    def value(self, operand: Operand) -> ir.Value:
        match operand:
            case Constant(kind=Kind.TEXT, value=text):
                return self.rt.text(text)
            case Constant(kind=kind, value=number):
                return ir.Constant(_MACHINE_TYPE[kind], number)
            case NamedValue(name=name, kind=kind):
                return self.b.load(self.slot(name, kind), name=name)
            case Temporary(number=number):
                return self.temporaries[number]
        raise TypeError(f"Back end has no rule for {operand}")

    def call(self, helper: str, *args: ir.Value) -> ir.Value:
        return self.b.call(self.rt.helper(helper), list(args))

    def calculate(self, step: Calculate) -> ir.Value:
        left, right = self.value(step.left), self.value(step.right)
        if step.op == "join":
            return self.call("alk_join", left, right)
        if step.stop_message and not (isinstance(step.right, Constant) and step.right.value != 0):
            self.stop_if_zero(right, step.target.kind, step.stop_message)
        table = _DECIMAL_MATHS if step.target.kind is Kind.DECIMAL else _WHOLE_MATHS
        return getattr(self.b, table[step.op])(left, right)

    def stop_if_zero(self, value: ir.Value, kind: Kind, message: str) -> None:
        """Dividing by zero stops the program with a message, instead of crashing."""
        zero = ir.Constant(_MACHINE_TYPE[kind], 0)
        is_zero = self.b.fcmp_ordered("==", value, zero) if kind is Kind.DECIMAL else self.b.icmp_signed("==", value, zero)
        stop, go_on = self.main.append_basic_block("divide_by_zero"), self.main.append_basic_block("go_on")
        self.b.cbranch(is_zero, stop, go_on)
        self.b.position_at_end(stop)
        self.call("alk_stop", self.rt.text(message))
        self.b.unreachable()
        self.b.position_at_end(go_on)

    def step(self, instruction) -> None:
        match instruction:
            case StoreName(name=name, operand=operand):
                self.b.store(self.value(operand), self.slot(name, operand.kind))
            case ShowValue(operand=operand):
                self.call(_SHOW_HELPER[operand.kind], self.value(operand))
            case Calculate(target=target):
                self.temporaries[target.number] = self.calculate(instruction)
            case Negate(target=target, operand=operand):
                value = self.value(operand)
                self.temporaries[target.number] = self.b.fneg(value) if target.kind is Kind.DECIMAL else self.b.neg(value)
            case ToDecimal(target=target, operand=operand):
                self.temporaries[target.number] = self.b.sitofp(self.value(operand), F64)
            case ToText(target=target, operand=operand):
                self.temporaries[target.number] = self.call(_TEXT_HELPER[operand.kind], self.value(operand))
            case AskFor(target=target, prompt=prompt):
                self.temporaries[target.number] = self.call(_ASK_HELPER[target.kind], self.value(prompt))
            case _:
                raise TypeError(f"Back end has no rule for {instruction}")


def build_module(program: InstructionList, triple: str | None = None) -> ir.Module:
    """Write the program as LLVM IR: a `main` function that runs each instruction in order."""
    module = ir.Module(name="alankar_program")
    module.triple = triple or llvm.get_process_triple()
    m = _MainBuilder(module)

    if _needs_utf8_console(program):
        m.call("alk_use_utf8_console")

    for instruction in program.instructions:
        m.step(instruction)

    m.b.ret(ir.Constant(I32, 0))  # exit code 0 means "finished without problems"
    return module


def _needs_utf8_console(program: InstructionList) -> bool:
    """Text in other languages, or answers typed by a person (which could be in any language)."""
    return any(isinstance(i, AskFor) for i in program.instructions) or any(
        c.kind is Kind.TEXT and not str(c.value).isascii() for c in program.constants())


def compile_to_object(module: ir.Module, optimise: int = 2) -> tuple[bytes, str]:
    """Hand the IR to LLVM. Returns (object file bytes, the optimised IR as text)."""
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()

    compiled = llvm.parse_assembly(str(module))
    compiled.verify()

    target = llvm.Target.from_triple(compiled.triple)
    machine = target.create_target_machine(opt=optimise, reloc="default", codemodel="default")
    compiled.data_layout = str(machine.target_data)

    if optimise:
        tuning = llvm.create_pipeline_tuning_options(speed_level=optimise)
        passes = llvm.create_pass_builder(machine, tuning)
        passes.getModulePassManager().run(compiled, passes)

    return machine.emit_object(compiled), str(compiled)

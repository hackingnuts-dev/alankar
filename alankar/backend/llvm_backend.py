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
from ..translator.instructions import Constant, InstructionList, NamedValue, Operand, ShowValue, StoreName

# How each kind of value is held in the machine.
_MACHINE_TYPE = {Kind.TEXT: PTR, Kind.WHOLE: I64, Kind.DECIMAL: F64}
_SHOW_HELPER = {Kind.TEXT: "alk_show_text", Kind.WHOLE: "alk_show_whole", Kind.DECIMAL: "alk_show_decimal"}


class _MainBuilder:
    def __init__(self, module: ir.Module):
        self.rt = Runtime(module)
        self.main = ir.Function(module, ir.FunctionType(I32, []), name="main")
        self.b = ir.IRBuilder(self.main.append_basic_block("start"))
        self.slots: dict[str, ir.AllocaInstr] = {}  # one memory slot per name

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
        raise TypeError(f"Back end has no rule for {operand}")


def build_module(program: InstructionList, triple: str | None = None) -> ir.Module:
    """Write the program as LLVM IR: a `main` function that runs each instruction in order."""
    module = ir.Module(name="alankar_program")
    module.triple = triple or llvm.get_process_triple()
    m = _MainBuilder(module)

    if _has_non_ascii_text(program):
        m.b.call(m.rt.helper("alk_use_utf8_console"), [])

    for instruction in program.instructions:
        match instruction:
            case StoreName(name=name, operand=operand):
                m.b.store(m.value(operand), m.slot(name, operand.kind))
            case ShowValue(operand=operand):
                m.b.call(m.rt.helper(_SHOW_HELPER[operand.kind]), [m.value(operand)])
            case _:
                raise TypeError(f"Back end has no rule for {instruction}")

    m.b.ret(ir.Constant(I32, 0))  # exit code 0 means "finished without problems"
    return module


def _has_non_ascii_text(program: InstructionList) -> bool:
    return any(
        isinstance(op, Constant) and op.kind is Kind.TEXT and not str(op.value).isascii()
        for op in (i.operand for i in program.instructions)
    )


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

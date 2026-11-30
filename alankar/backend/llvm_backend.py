"""Back end, part 1: internal instructions -> LLVM IR -> optimised machine code.

LLVM is the engine behind Rust, Swift and Clang. We describe the program in
LLVM's intermediate representation (IR); LLVM optimises it and produces a
native object file (.obj) for this machine.
"""

from __future__ import annotations

from llvmlite import binding as llvm
from llvmlite import ir

from ..kinds import AnyKind, ChoiceKind, Kind, ListKind, RecordKind
from ..runtime import F64, I32, I64, PTR, VOID, Runtime
from ..translator import instructions as ins
from ..translator.instructions import (AskFor, Calculate, Constant, InstructionList, NamedValue, Negate, Operand,
                                      ShowValue, StoreName, Temporary, ToDecimal, ToText)

# How each kind of value is held in the machine.
BOOL = ir.IntType(1)
_MACHINE_TYPE = {Kind.TEXT: PTR, Kind.WHOLE: I64, Kind.DECIMAL: F64, Kind.YES_NO: BOOL}
_SHOW_HELPER = {Kind.TEXT: "alk_show_text", Kind.WHOLE: "alk_show_whole", Kind.DECIMAL: "alk_show_decimal",
                Kind.YES_NO: "alk_show_yes_no"}
# How each comparison is asked of the machine: signed whole numbers, ordered decimals, and
# text (by comparing what strcmp gives back with 0).
_COMPARE = {"is": "==", "is not": "!=", "more": ">", "less": "<", "at least": ">=", "at most": "<="}
def machine_type(kind: AnyKind) -> ir.Type:
    if isinstance(kind, (ListKind, RecordKind, ChoiceKind)) or kind is Kind.NOTHING:
        return PTR  # a choice is kept as its own word, like text
    return _MACHINE_TYPE[kind]


_TEXT_HELPER = {Kind.WHOLE: "alk_whole_to_text", Kind.DECIMAL: "alk_decimal_to_text"}
_ASK_HELPER = {Kind.TEXT: "alk_read_line", Kind.DECIMAL: "alk_read_number"}
# LLVM's instruction for each kind of maths (whole numbers, decimal numbers).
_WHOLE_MATHS = {"plus": "add", "minus": "sub", "times": "mul", "remainder": "srem", "whole_divide": "sdiv"}
_DECIMAL_MATHS = {"plus": "fadd", "minus": "fsub", "times": "fmul", "divide": "fdiv", "remainder": "frem"}


class _FunctionBuilder:
    """Writes the machine code of one function: main, or a taught sentence."""

    def __init__(self, rt: Runtime, function: ir.Function, functions: dict[str, ir.Function]):
        self.rt = rt
        self.main = function
        self.functions = functions  # every taught sentence, so any can be used from anywhere
        self.b = ir.IRBuilder(self.main.append_basic_block("start"))
        self.slots: dict[str, ir.AllocaInstr] = {}  # one memory slot per name
        self.temporaries: dict[int, ir.Value] = {}  # answers worked out by earlier steps
        self.blocks: dict[int, ir.Block] = {}       # one block of machine code per label

    def slot(self, name: str, kind: Kind) -> ir.AllocaInstr:
        if name not in self.slots:
            # Slots go at the very start of main, where LLVM turns them into registers.
            with self.b.goto_entry_block():
                self.b.position_at_start(self.main.entry_basic_block)
                self.slots[name] = self.b.alloca(machine_type(kind), name=name)
        return self.slots[name]

    def value(self, operand: Operand) -> ir.Value:
        match operand:
            case Constant(kind=Kind.TEXT, value=text) | Constant(kind=ChoiceKind(), value=text):
                return self.rt.text(text)
            case Constant(kind=kind, value=number):
                return ir.Constant(machine_type(kind), int(number) if kind is Kind.YES_NO else number)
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
        if step.op == "power":
            if step.target.kind is Kind.DECIMAL:
                return self.b.call(self.rt.outside_function("pow", F64, [F64, F64]), [left, right])
            if not (isinstance(step.right, Constant) and step.right.value >= 0):
                self.stop_unless(self.b.icmp_signed(">=", right, ir.Constant(I64, 0)), step.stop_message)
            return self.call("alk_power_whole", left, right, self.rt.text(step.too_big_message))
        if step.stop_message and not (isinstance(step.right, Constant) and step.right.value != 0):
            self.stop_if_zero(right, step.target.kind, step.stop_message)
        table = _DECIMAL_MATHS if step.target.kind is Kind.DECIMAL else _WHOLE_MATHS
        return getattr(self.b, table[step.op])(left, right)

    def stop_if_zero(self, value: ir.Value, kind: Kind, message: str) -> None:
        """Dividing by zero stops the program with a message, instead of crashing."""
        zero = ir.Constant(machine_type(kind), 0)
        is_zero = self.b.fcmp_ordered("==", value, zero) if kind is Kind.DECIMAL else self.b.icmp_signed("==", value, zero)
        stop, go_on = self.main.append_basic_block("divide_by_zero"), self.main.append_basic_block("go_on")
        self.b.cbranch(is_zero, stop, go_on)
        self.b.position_at_end(stop)
        self.call("alk_stop", self.rt.text(message))
        self.b.unreachable()
        self.b.position_at_end(go_on)

    def encode(self, value: ir.Value, kind: Kind) -> ir.Value:
        """Every list item and record field is kept in 8 bytes, whatever its kind."""
        if isinstance(kind, (ListKind, RecordKind, ChoiceKind)) or kind is Kind.TEXT:
            return self.b.ptrtoint(value, I64)
        match kind:
            case Kind.DECIMAL:
                return self.b.bitcast(value, I64)
            case Kind.TEXT:
                return self.b.ptrtoint(value, I64)
            case Kind.YES_NO:
                return self.b.zext(value, I64)
        return value

    def decode(self, bits: ir.Value, kind: Kind) -> ir.Value:
        if isinstance(kind, (ListKind, RecordKind, ChoiceKind)) or kind is Kind.TEXT:
            return self.b.inttoptr(bits, PTR)
        match kind:
            case Kind.DECIMAL:
                return self.b.bitcast(bits, F64)
            case Kind.TEXT:
                return self.b.inttoptr(bits, PTR)
            case Kind.YES_NO:
                return self.b.trunc(bits, BOOL)
        return bits

    def field_slot(self, record: ir.Value, index: int) -> ir.Value:
        return self.b.gep(record, [ir.Constant(I64, index)], source_etype=I64)

    def copy_record(self, record: ir.Value, kind: RecordKind) -> ir.Value:
        """A deep copy, so changing the copy (or anything inside it) never changes the original."""
        copy = self.b.call(self.rt.outside_function("malloc", PTR, [I64]), [ir.Constant(I64, 8 * len(kind.fields))])
        for index, (_, field_kind) in enumerate(kind.fields):
            bits = self.b.load(self.field_slot(record, index), typ=I64)
            if isinstance(field_kind, RecordKind):
                bits = self.b.ptrtoint(self.copy_record(self.b.inttoptr(bits, PTR), field_kind), I64)
            elif isinstance(field_kind, ListKind):
                bits = self.b.ptrtoint(self.call("alk_list_copy", self.b.inttoptr(bits, PTR)), I64)
            self.b.store(bits, self.field_slot(copy, index))
        return copy

    def block(self, label: int) -> ir.Block:
        if label not in self.blocks:
            self.blocks[label] = self.main.append_basic_block(f"L{label}")
        return self.blocks[label]

    def after_jump(self) -> None:
        """Steps after a jump and before the next label can never run; give them a block of their own."""
        self.b.position_at_end(self.main.append_basic_block("unreachable"))

    def compare(self, op: str, left_operand: Operand, right_operand: Operand) -> ir.Value:
        left, right = self.value(left_operand), self.value(right_operand)
        match left_operand.kind:
            case Kind.DECIMAL:
                return self.b.fcmp_ordered(_COMPARE[op], left, right)
            case Kind.TEXT | ChoiceKind():
                strcmp = self.rt.outside_function("strcmp", I32, [PTR, PTR])
                order = self.b.call(strcmp, [left, right])
                return self.b.icmp_signed(_COMPARE[op], order, ir.Constant(I32, 0))
            case _:
                return self.b.icmp_signed(_COMPARE[op], left, right)

    def stop_unless(self, ok: ir.Value, message: str, *values: ir.Value) -> None:
        """If ok is no, stop the program with the message (with values: a printf form filled in with them)."""
        stop, go_on = self.main.append_basic_block("stop"), self.main.append_basic_block("go_on")
        self.b.cbranch(ok, go_on, stop)
        self.b.position_at_end(stop)
        if values:
            self.call("alk_stop_with", self.rt.text(message), *values)
        else:
            self.call("alk_stop", self.rt.text(message))
        self.b.unreachable()
        self.b.position_at_end(go_on)

    def step(self, instruction) -> None:
        match instruction:
            case StoreName(name=name, operand=operand):
                self.b.store(self.value(operand), self.slot(name, operand.kind))
            case ShowValue(operand=operand) if isinstance(operand.kind, ChoiceKind):
                self.call("alk_show_text", self.value(operand))
            case ShowValue(operand=operand) if isinstance(operand.kind, ListKind):
                self.call("alk_show_text", self.call(list_text_helper(operand.kind), self.value(operand)))
            case ShowValue(operand=operand):
                self.call(_SHOW_HELPER[operand.kind], self.value(operand))
            case Calculate(target=target):
                self.temporaries[target.number] = self.calculate(instruction)
            case Negate(target=target, operand=operand):
                value = self.value(operand)
                self.temporaries[target.number] = self.b.fneg(value) if target.kind is Kind.DECIMAL else self.b.neg(value)
            case ins.ToWhole(target=target, operand=operand, stop_message=message):
                value = self.value(operand)
                whole = self.b.fptosi(value, I64)
                exact = self.b.fcmp_ordered("==", self.b.sitofp(whole, F64), value)
                self.stop_unless(exact, message.replace("%", "%%").format("%g"), value)
                self.temporaries[target.number] = whole
            case ToDecimal(target=target, operand=operand):
                self.temporaries[target.number] = self.b.sitofp(self.value(operand), F64)
            case ToText(target=target, operand=operand) if operand.kind is Kind.YES_NO:
                self.temporaries[target.number] = self.b.select(
                    self.value(operand), self.rt.text("yes"), self.rt.text("no"))
            case ToText(target=target, operand=operand) if isinstance(operand.kind, ListKind):
                self.temporaries[target.number] = self.call(list_text_helper(operand.kind), self.value(operand))
            case ToText(target=target, operand=operand):
                self.temporaries[target.number] = self.call(_TEXT_HELPER[operand.kind], self.value(operand))
            case ins.MakeList(target=target, items=items):
                made = self.call("alk_list_new", ir.Constant(I64, len(items)))
                for item in items:
                    self.call("alk_list_push", made, self.encode(self.value(item), item.kind))
                self.temporaries[target.number] = made
            case ins.ListAdd(items=items, item=item):
                self.call("alk_list_push", self.value(items), self.encode(self.value(item), item.kind))
            case ins.ListLength(target=target, items=items):
                self.temporaries[target.number] = self.call("alk_list_length", self.value(items))
            case ins.TextLength(target=target, text=text):
                self.temporaries[target.number] = self.call("alk_text_length", self.value(text))
            case ins.ListItem(target=target, items=items, position=position, stop_message=message):
                bits = self.call("alk_list_get", self.value(items), self.value(position), self.rt.text(message))
                self.temporaries[target.number] = self.decode(bits, target.kind)
            case ins.Call(target=target, function=name, argument=argument):
                answer = self.b.call(self.functions[name], [self.value(argument)] if argument is not None else [])
                if target is not None:
                    self.temporaries[target.number] = answer
            case ins.Fail(message=message):
                self.call("alk_fail", self.value(message))
            case ins.IfFailed(label=label):
                carry_on = self.main.append_basic_block("carry_on")
                self.b.cbranch(self.call("alk_failed"), self.block(label), carry_on)
                self.b.position_at_end(carry_on)
            case ins.TextTool(target=target, tool=tool, operands=operands):
                self.temporaries[target.number] = self.call(f"alk_{tool}", *(self.value(o) for o in operands))
            case ins.Stop(message=message):
                self.call("alk_stop", self.rt.text(message))
                self.b.unreachable()
                self.after_jump()
            case ins.ClearFailure():
                self.call("alk_clear_failure")
            case ins.StopIfFailed(where=where):
                self.call("alk_stop_if_failed", self.rt.text(where))
            case ins.LeaveFailed():
                returns = self.main.function_type.return_type
                if isinstance(returns, ir.VoidType):
                    self.b.ret_void()
                else:
                    self.b.ret(ir.Constant(returns, None))  # never used: whoever called it checks the failure
                self.after_jump()
            case ins.GiveBack(value=value):
                self.b.ret(self.value(value))
                self.after_jump()
            case ins.MakeRecord(target=target, values=values):
                record = self.b.call(self.rt.outside_function("malloc", PTR, [I64]), [ir.Constant(I64, 8 * len(values))])
                for index, value in enumerate(values):
                    self.b.store(self.encode(self.value(value), value.kind), self.field_slot(record, index))
                self.temporaries[target.number] = record
            case ins.GetField(target=target, record=record, index=index):
                bits = self.b.load(self.field_slot(self.value(record), index), typ=I64)
                self.temporaries[target.number] = self.decode(bits, target.kind)
            case ins.SetField(record=record, index=index, value=value):
                self.b.store(self.encode(self.value(value), value.kind), self.field_slot(self.value(record), index))
            case ins.CopyRecord(target=target, record=record):
                self.temporaries[target.number] = self.copy_record(self.value(record), target.kind)
            case ins.CopyList(target=target, items=items):
                self.temporaries[target.number] = self.call("alk_list_copy", self.value(items))
            case ins.ListToDecimal(target=target, items=items):
                self.temporaries[target.number] = self.call("alk_list_to_decimal", self.value(items))
            case ins.Compare(target=target, op=op, left=left, right=right):
                self.temporaries[target.number] = self.compare(op, left, right)
            case ins.Contains(target=target, container=container, item=item):
                inside, looked_for = self.value(container), self.value(item)
                if container.kind is Kind.TEXT:
                    strstr = self.rt.outside_function("strstr", PTR, [PTR, PTR])
                    found = self.b.call(strstr, [inside, looked_for])
                    answer = self.b.icmp_unsigned("!=", found, ir.Constant(PTR, None))
                else:
                    how = 1 if item.kind is Kind.DECIMAL else 2 if item.kind is Kind.TEXT or isinstance(item.kind, ChoiceKind) else 0
                    answer = self.call("alk_list_contains", inside, self.encode(looked_for, item.kind), ir.Constant(I64, how))
                self.temporaries[target.number] = answer
            case ins.Not(target=target, operand=operand):
                self.temporaries[target.number] = self.b.not_(self.value(operand))
            case ins.Label(number=number):
                if not self.b.block.is_terminated:
                    self.b.branch(self.block(number))
                self.b.position_at_end(self.block(number))
            case ins.Jump(label=label):
                self.b.branch(self.block(label))
                self.after_jump()
            case ins.Branch(condition=condition, if_yes=yes, if_no=no):
                self.b.cbranch(self.value(condition), self.block(yes), self.block(no))
                self.after_jump()
            case AskFor(target=target, prompt=prompt):
                self.temporaries[target.number] = self.call(_ASK_HELPER[target.kind], self.value(prompt))
            case _:
                raise TypeError(f"Back end has no rule for {instruction}")


def list_text_helper(kind: ListKind) -> str:
    """The runtime helper that writes a list of this kind as text: 1, 2, 3"""
    item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
    return f"alk_list_to_text_{item.name.lower()}"


def build_module(program: InstructionList, triple: str | None = None) -> ir.Module:
    """Write the program as LLVM IR: a `main` function that runs each instruction in order."""
    module = ir.Module(name="alankar_program")
    module.triple = triple or llvm.get_process_triple()
    rt = Runtime(module)

    # Every taught sentence first, so main and the sentences themselves can use any of them.
    functions: dict[str, ir.Function] = {}
    for f in program.functions:
        returns = machine_type(f.result_kind) if f.result_kind is not None else VOID
        params = [machine_type(f.param_kind)] if f.param else []
        made = ir.Function(module, ir.FunctionType(returns, params), name="taught." + f.name.replace(" ", "_"))
        made.linkage = "internal"
        functions[f.name] = made

    m = _FunctionBuilder(rt, ir.Function(module, ir.FunctionType(I32, []), name="main"), functions)
    if _needs_utf8_console(program):
        m.call("alk_use_utf8_console")
    for instruction in program.instructions:
        m.step(instruction)
    m.b.ret(ir.Constant(I32, 0))  # exit code 0 means "finished without problems"

    for f in program.functions:
        body = _FunctionBuilder(rt, functions[f.name], functions)
        if f.param:
            body.b.store(functions[f.name].args[0], body.slot(f.param, f.param_kind))
        for instruction in f.instructions:
            body.step(instruction)
        if not body.b.block.is_terminated:
            if f.result_kind is not None:
                body.call("alk_stop", rt.text(f.no_answer_message))
                body.b.unreachable()
            else:
                body.b.ret_void()
    return module


def _needs_utf8_console(program: InstructionList) -> bool:
    """Text in other languages, or answers typed by a person (which could be in any language)."""
    every = program.instructions + [i for f in program.functions for i in f.instructions]
    return any(isinstance(i, AskFor) for i in every) or any(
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

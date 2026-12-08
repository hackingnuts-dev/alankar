"""Back end, part 1: internal instructions -> LLVM IR -> optimised machine code.

LLVM is the engine behind Rust, Swift and Clang. We describe the program in
LLVM's intermediate representation (IR); LLVM optimises it and produces a
native object file (.obj) for this machine.
"""

from __future__ import annotations

import re
import sys
import threading

from llvmlite import binding as llvm
from llvmlite import ir

from ..kinds import ChannelKind, MatrixKind, AnyKind, ChoiceKind, Kind, ListKind, MaybeKind, OutsideKind, RecordKind, SentenceKind, TableKind, VariantKind
from ..runtime import F64, I32, I64, PTR, VOID, Runtime
from ..runtime.exact import pack_constant
from ..runtime.helpers import I8, _each_item, _field, LENGTH, ITEMS, CAPACITY
from ..translator import instructions as ins
from ..translator.instructions import (AskFor, Calculate, Constant, InstructionList, NamedValue, Negate, Operand, Place,
                                      ShowValue, StoreName, Temporary, ToDecimal, ToText)

# How each kind of value is held in the machine.
BOOL = ir.IntType(1)
_MACHINE_TYPE = {Kind.TEXT: PTR, Kind.WHOLE: I64, Kind.DECIMAL: F64, Kind.YES_NO: BOOL, Kind.DATE: I64,
                 Kind.COMPLEX: PTR,  # a complex number: where its two parts (decimals) are kept
                 Kind.HUGE: PTR}     # a huge whole number: where its sign and groups of digits are kept
_SHOW_HELPER = {Kind.TEXT: "alk_show_text", Kind.WHOLE: "alk_show_whole", Kind.DECIMAL: "alk_show_decimal",
                Kind.YES_NO: "alk_show_yes_no", Kind.DATE: "alk_show_date", Kind.COMPLEX: "alk_show_complex",
                Kind.HUGE: "alk_huge_show"}
# How each comparison is asked of the machine: signed whole numbers, ordered decimals, and
# text (by comparing what strcmp gives back with 0).
_COMPARE = {"is": "==", "is not": "!=", "more": ">", "less": "<", "at least": ">=", "at most": "<="}
class _ThisBuild(threading.local):
    """How the program being built on this thread works: each thread its own, so programs can be built side by
    side (the speed tests and tests/test_linux.py build several at once; a shared one let a program built with
    'use exact decimals' be made with ordinary decimals, or the other way round)."""

    def __init__(self):
        self.modes = {"exact": False}

    def __getitem__(self, name):
        return self.modes[name]

    def __setitem__(self, name, value):
        self.modes[name] = value


_MODE = _ThisBuild()  # _MODE["exact"]: set while a program with 'use exact decimals' is built


def machine_type(kind: AnyKind) -> ir.Type:
    if kind is Kind.DECIMAL and _MODE["exact"]:
        return I64  # an exact decimal: its digits and how many come after the point, in 8 bytes
    if isinstance(kind, SentenceKind):
        return I64  # which sentence is known from the kind itself; the value is never used
    if isinstance(kind, (ListKind, RecordKind, ChoiceKind, TableKind, VariantKind, MaybeKind, ChannelKind, OutsideKind)) or kind is Kind.NOTHING:
        return PTR  # a choice is kept as its own word, like text
    return _MACHINE_TYPE[kind]


_TEXT_HELPER = {Kind.WHOLE: "alk_whole_to_text", Kind.DECIMAL: "alk_decimal_to_text", Kind.DATE: "alk_date_text",
                Kind.COMPLEX: "alk_complex_text", Kind.HUGE: "alk_huge_text"}
_ASK_HELPER = {Kind.TEXT: "alk_read_line", Kind.DECIMAL: "alk_read_number", Kind.WHOLE: "alk_read_whole",
               Kind.HUGE: "alk_read_huge"}
# LLVM's instruction for each kind of maths (whole numbers, decimal numbers).
_WHOLE_MATHS = {"plus": "add", "minus": "sub", "times": "mul", "remainder": "srem", "whole_divide": "sdiv",
               "bit_and": "and_", "bit_or": "or_", "bit_xor": "xor", "shift_left": "shl", "shift_right": "ashr"}
_DECIMAL_MATHS = {"plus": "fadd", "minus": "fsub", "times": "fmul", "divide": "fdiv", "remainder": "frem"}


class _FunctionBuilder:
    """Writes the machine code of one function: main, or a taught sentence."""

    def __init__(self, rt: Runtime, function: ir.Function, functions: dict[str, ir.Function], shared: bool = False):
        self.rt = rt
        self.shared = shared  # the program's names are kept where every function can reach them (a website's)
        self.main = function
        self.functions = functions  # every taught sentence, so any can be used from anywhere
        self.b = ir.IRBuilder(self.main.append_basic_block("start"))
        self.slots: dict[str, ir.AllocaInstr] = {}  # one memory slot per name
        self.kinds: dict = {}                       # and the kind of value it holds
        self.temporaries: dict[int, ir.Value] = {}  # answers worked out by earlier steps
        self.blocks: dict[int, ir.Block] = {}       # one block of machine code per label

    def slot(self, name: str, kind: Kind) -> ir.AllocaInstr:
        if name not in self.slots and self.shared:  # (kept with the program, not in this function)
            self.slots[name] = self.rt.global_value(f"alk.name.{name}", machine_type(kind))
            self.kinds[name] = kind
        if name not in self.slots:
            # Slots go at the very start of main, where LLVM turns them into registers.
            with self.b.goto_entry_block():
                self.b.position_at_start(self.main.entry_basic_block)
                self.slots[name] = self.b.alloca(machine_type(kind), name=name)
                if getattr(self.rt, "debugging", False):  # the debugger may look before it has a value
                    self.b.store(ir.Constant(machine_type(kind), None), self.slots[name])
            self.kinds[name] = kind
        return self.slots[name]

    def value(self, operand: Operand) -> ir.Value:
        match operand:
            case Place(name=name, kind=kind):  # where the name's value is kept (for a sentence that changes it)
                return self.slot(name, kind)
            case Constant(kind=Kind.TEXT, value=text) | Constant(kind=ChoiceKind(), value=text):
                return self.rt.text(text)
            case Constant(kind=kind, value=None) if machine_type(kind) is PTR:
                return ir.Constant(PTR, None)  # nothing
            case Constant(kind=Kind.COMPLEX, value=number):
                return _complex_constant(self.rt, number)
            case Constant(kind=Kind.HUGE, value=number):
                return _huge_constant(self.rt, number)
            case Constant(kind=Kind.DECIMAL, value=number) if _MODE["exact"]:
                return ir.Constant(I64, pack_constant(number))
            case Constant(kind=kind, value=number):
                return ir.Constant(machine_type(kind), int(number) if kind is Kind.YES_NO else number)
            case NamedValue(name=name, kind=kind):
                return self.b.load(self.slot(name, kind), typ=machine_type(kind), name=name)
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
        if step.too_big_message and step.op in ("plus", "minus", "times"):  # (unless wrapping maths)
            checked = {"plus": self.b.sadd_with_overflow, "minus": self.b.ssub_with_overflow,
                       "times": self.b.smul_with_overflow}[step.op](left, right)
            answer, overflowed = self.b.extract_value(checked, 0), self.b.extract_value(checked, 1)
            zero = ir.Constant(I64, 0)
            if step.op == "times":  # signs differ: the true answer is below the smallest whole number
                too_small = self.b.xor(self.b.icmp_signed("<", left, zero), self.b.icmp_signed("<", right, zero))
            else:
                too_small = self.b.icmp_signed("<", left, zero)
            with self.b.if_then(overflowed, likely=False):
                self.b.call(self.rt.helper("alk_stop"), [self.b.select(
                    too_small, self.rt.text(step.stop_message), self.rt.text(step.too_big_message))])
            return answer
        if step.op.startswith("shift_"):  # more than 63 places would leave LLVM's answer undefined
            if not (isinstance(step.right, Constant) and 0 <= step.right.value <= 63):
                fits = self.b.icmp_unsigned("<=", right, ir.Constant(I64, 63))
                self.stop_unless(fits, step.stop_message, self.b.sitofp(right, F64))
            return getattr(self.b, _WHOLE_MATHS[step.op])(left, right)
        if step.stop_message and not (isinstance(step.right, Constant) and step.right.value != 0):
            self.stop_if_zero(right, step.target.kind, step.stop_message)
        table = _DECIMAL_MATHS if step.target.kind is Kind.DECIMAL else _WHOLE_MATHS
        if step.op in ("remainder", "whole_divide") and step.target.kind is not Kind.DECIMAL and not (
                isinstance(step.right, Constant) and step.right.value != -1):
            # The smallest whole number divided by minus 1 is one past the largest, which the processor can't
            # give (it crashes, and LLVM leaves the answer undefined): divide by 1 then, and turn the answer
            # round. The remainder is 0; the whole part stops (or wraps round with wrapping maths).
            minus_one = self.b.icmp_signed("==", right, ir.Constant(I64, -1))
            divided = getattr(self.b, table[step.op])(left, self.b.select(minus_one, ir.Constant(I64, 1), right))
            if step.op == "remainder":
                return self.b.select(minus_one, ir.Constant(I64, 0), divided)
            if step.too_big_message:
                smallest = self.b.icmp_signed("==", left, ir.Constant(I64, -9223372036854775808))
                with self.b.if_then(self.b.and_(minus_one, smallest), likely=False):
                    self.b.call(self.rt.helper("alk_stop"), [self.rt.text(step.too_big_message)])
            return self.b.select(minus_one, self.b.neg(left), divided)
        answer = getattr(self.b, table[step.op])(left, right)
        if step.target.kind is Kind.DECIMAL and step.op in ("plus", "minus", "times") and not self.rt.strict:
            # a times b plus c may become one fused multiply-add (rounded once, so a little more exact), as C
            # and C++ allow by default; only a processor that has the instruction does it. Not in strict mode:
            # there every decimal step is rounded on its own, so the answer is the same on every computer
            answer.flags.append("contract")
        return answer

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

    def entry_slot(self, kind: ir.Type) -> ir.Value:
        """Room on the stack, made once at the start of the function (so a loop doesn't keep making more)."""
        with self.b.goto_entry_block():
            self.b.position_at_start(self.main.entry_basic_block)
            return self.b.alloca(kind)

    def python_call(self, target, function, arguments) -> None:
        """A Python function or method, called through the Python bridge (alankar/bridges/python_bridge.c)."""
        from ..bridges.python import kind_code, python_setup
        count = len(arguments)
        module = self.rt.module
        kinds = ir.GlobalVariable(module, ir.ArrayType(I32, max(count, 1)), name=module.get_unique_name("alk_py_kinds"))
        kinds.initializer = ir.Constant(ir.ArrayType(I32, max(count, 1)),
                                        [kind_code(k) for k in function.param_kinds] or [0])
        kinds.global_constant, kinds.linkage = True, "internal"
        values, answer, problem = self.bridge_slots(arguments)
        slot = (ir.Constant(PTR, None) if function.method else
                self.rt.global_value(f"alk_py_function.{function.python}.{function.outside_name}", PTR))
        bridge = self.rt.c_function("alk_py_call", I32, [PTR, PTR, PTR, I32, I32, PTR, PTR, I32, PTR, PTR, PTR, PTR])
        self.call("alk_out_flush")  # the program's output so far, before anything Python writes
        failed = self.b.call(bridge, [
            slot, self.rt.text(function.python), self.rt.text(function.outside_name), ir.Constant(I32, int(function.method)),
            ir.Constant(I32, count), kinds, values, ir.Constant(I32, kind_code(function.result_kind)), answer, problem,
            self.rt.outside_function("malloc", PTR, [I64]), self.rt.text(python_setup().config)])
        self.bridge_answer(failed, answer, problem, target)

    def bridge_slots(self, arguments) -> tuple:
        """The values given to a bridge, each in an 8-byte slot (a decimal as a C double's bits), and room for
        its answer and for what went wrong."""
        values = self.entry_slot(ir.ArrayType(I64, max(len(arguments), 1)))
        answer, problem = self.entry_slot(I64), self.entry_slot(PTR)
        for i, operand in enumerate(arguments):
            value = self.value(operand)
            if operand.kind is Kind.DECIMAL:
                value = self.b.bitcast(self.to_double(value) if _MODE["exact"] else value, I64)
            else:
                value = self.encode(value, operand.kind)
            self.b.store(value, self.b.gep(values, [ir.Constant(I32, 0), ir.Constant(I32, i)]))
        self.b.store(ir.Constant(I64, 0), answer)
        return values, answer, problem

    def bridge_answer(self, failed, answer, problem, target) -> None:
        """After a bridge's function: a failure if it says so, otherwise its answer (if one is wanted)."""
        with self.b.if_then(self.b.icmp_signed("!=", failed, ir.Constant(I32, 0)), likely=False):
            self.call("alk_fail", self.b.load(problem, typ=PTR))
        if target is not None:
            bits = self.b.load(answer, typ=I64)
            if target.kind is Kind.DECIMAL:
                number = self.b.bitcast(bits, F64)
                self.temporaries[target.number] = (self.call("alk_exact_from_double", number) if _MODE["exact"]
                                                   else number)
            else:
                self.temporaries[target.number] = self.decode(bits, target.kind)

    def bridge_call(self, target, symbol: str, arguments) -> None:
        """One of a bridge's functions, all of one shape: int f(values, &answer, &problem, alloc)."""
        values, answer, problem = self.bridge_slots(arguments)
        function = self.rt.c_function(symbol, I32, [PTR, PTR, PTR, PTR])
        self.call("alk_out_flush")  # the program's output so far, before anything the bridge writes
        failed = self.b.call(function, [values, answer, problem, self.rt.outside_function("malloc", PTR, [I64])])
        self.bridge_answer(failed, answer, problem, target)

    def encode(self, value: ir.Value, kind: Kind) -> ir.Value:
        """Every list item and record field is kept in 8 bytes, whatever its kind."""
        if isinstance(kind, (ListKind, RecordKind, ChoiceKind, TableKind, VariantKind, MaybeKind, ChannelKind, OutsideKind)) or kind in (
                Kind.TEXT, Kind.COMPLEX, Kind.HUGE):
            return self.b.ptrtoint(value, I64)
        match kind:
            case Kind.DECIMAL:
                return value if _MODE["exact"] else self.b.bitcast(value, I64)
            case Kind.TEXT:
                return self.b.ptrtoint(value, I64)
            case Kind.YES_NO:
                return self.b.zext(value, I64)
        return value

    def decode(self, bits: ir.Value, kind: Kind) -> ir.Value:
        if isinstance(kind, (ListKind, RecordKind, ChoiceKind, TableKind, VariantKind, MaybeKind, ChannelKind, OutsideKind)) or kind in (
                Kind.TEXT, Kind.COMPLEX, Kind.HUGE):
            return self.b.inttoptr(bits, PTR)
        match kind:
            case Kind.DECIMAL:
                return bits if _MODE["exact"] else self.b.bitcast(bits, F64)
            case Kind.TEXT:
                return self.b.inttoptr(bits, PTR)
            case Kind.YES_NO:
                return self.b.trunc(bits, BOOL)
        return bits

    def list_add(self, items: ir.Value, item: Operand, kind) -> None:
        bits = self.encode(self.value(item), item.kind)
        if isinstance(kind, ListKind) and kind.unique:  # a set: only if it isn't there yet
            self.call("alk_list_add_unique", items, bits, _how(item.kind))
        else:  # written here: the list's length and room, and the item; only growing it is a call
            length = self.tagged(self.b.load(_field(self.b, items, LENGTH), typ=I64), "list")
            room = self.tagged(self.b.load(_field(self.b, items, CAPACITY), typ=I64), "list")
            with self.b.if_then(self.b.icmp_signed("==", length, room), likely=False):
                self.call("alk_list_grow", items)
            memory = self.tagged(self.b.load(_field(self.b, items, ITEMS), typ=PTR), "list")
            self.tagged(self.b.store(bits, self.b.gep(memory, [length], source_etype=I64)), "list item")
            self.tagged(self.b.store(self.b.add(length, ir.Constant(I64, 1)), _field(self.b, items, LENGTH)), "list")

    def table_part(self, table: ir.Value, which: int) -> ir.Value:
        """A table's keys (0) or values (1) list."""
        return self.b.load(self.b.gep(table, [ir.Constant(I64, which)], source_etype=PTR), typ=PTR)

    def table_put(self, table: ir.Value, key: Operand, value: Operand) -> None:
        self.call("alk_table_put", table, self.encode(self.value(key), key.kind),
                  self.encode(self.value(value), value.kind), _how(key.kind))

    def table_get(self, table: ir.Value, key: Operand, name: str, kind) -> ir.Value:
        """The value for the key; if there is none, fail ('There is no "pencil" in prices.') and give 0."""
        looked_for = self.value(key)
        at = self.call("alk_list_find", self.table_part(table, 0), self.encode(looked_for, key.kind), _how(key.kind))
        missing, found, done = (self.main.append_basic_block(n) for n in ("missing", "found", "done"))
        self.b.cbranch(self.b.icmp_signed("<", at, ir.Constant(I64, 0)), missing, found)
        self.b.position_at_end(missing)
        join = self.rt.helper("alk_join")
        shown = value_text(self.rt, self.b, looked_for, key.kind)
        if key.kind is Kind.TEXT:
            shown = self.b.call(join, [self.b.call(join, [self.rt.text('"'), shown]), self.rt.text('"')])
        message = self.b.call(join, [self.b.call(join, [self.rt.text("There is no "), shown]),
                                     self.rt.text(f" in {name}.")])
        self.call("alk_fail", message)
        self.b.branch(done)
        self.b.position_at_end(found)
        bits = self.call("alk_list_get", self.table_part(table, 1), self.b.add(at, ir.Constant(I64, 1)), self.rt.text(""))
        self.b.branch(done)
        self.b.position_at_end(done)
        result = self.b.phi(I64)
        result.add_incoming(ir.Constant(I64, 0), missing)
        result.add_incoming(bits, found)
        return self.decode(result, kind)

    def field_slot(self, record: ir.Value, index: int) -> ir.Value:
        return self.b.gep(record, [ir.Constant(I64, index)], source_etype=I64)

    def tagged(self, instruction, what: str):
        """Mark a load or store with what it reads or writes (see alias_tag), and give it back."""
        instruction.set_metadata("tbaa", alias_tag(self.rt, what))
        return instruction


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
                if op not in ("is", "is not"):  # in order: alphabetical, as sorting is ('apple' before 'Zebra');
                    ignoring_case = self.b.call(  # capitals only decide between otherwise equal words
                        self.rt.outside_function("_stricmp", I32, [PTR, PTR]), [left, right])
                    order = self.b.select(self.b.icmp_signed("==", ignoring_case, ir.Constant(I32, 0)), order,
                                          ignoring_case)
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

    def to_double(self, value: ir.Value) -> ir.Value:
        return self.call("alk_exact_to_double", value)

    def exact_step(self, instruction) -> bool:
        """'use exact decimals': the steps that work on decimals do it exactly. True if this step was one."""
        decimal = Kind.DECIMAL
        match instruction:
            case Calculate(target=target, op=op, left=left, right=right) if target.kind is decimal:
                a, b = self.value(left), self.value(right)
                if op == "power":
                    answer = self.b.call(self.rt.outside_function("pow", F64, [F64, F64]),
                                         [self.to_double(a), self.to_double(b)])
                    self.temporaries[target.number] = self.call("alk_exact_from_double", answer)
                    return True
                if op in ("divide", "remainder") and instruction.stop_message:
                    self.stop_unless(self.b.not_(self.call("alk_exact_is_zero", b)), instruction.stop_message)
                self.temporaries[target.number] = self.call(f"alk_exact_{op}", a, b)
            case Negate(target=target, operand=operand) if target.kind is decimal:
                self.temporaries[target.number] = self.call("alk_exact_negate", self.value(operand))
            case ins.ToWhole(target=target, operand=operand, stop_message=message):
                value = self.value(operand)
                self.stop_unless(self.call("alk_exact_is_whole", value), message.replace("%", "%%").format("%g"),
                                 self.to_double(value))
                self.temporaries[target.number] = self.call("alk_exact_to_whole", value)
            case ToDecimal(target=target, operand=operand):
                self.temporaries[target.number] = self.call("alk_exact_from_whole", self.value(operand))
            case ShowValue(operand=operand) if operand.kind is decimal:
                self.call("alk_exact_show", self.value(operand))
            case ToText(target=target, operand=operand) if operand.kind is decimal:
                self.temporaries[target.number] = self.call("alk_exact_text", self.value(operand))
            case AskFor(target=target, prompt=prompt) if target.kind is decimal:
                typed = self.call("alk_read_number", self.value(prompt), ir.Constant(I64, int(self.rt.strict)))
                self.temporaries[target.number] = self.call("alk_exact_from_double", typed)
            case ins.ListToDecimal(target=target, items=items):
                self.temporaries[target.number] = self.call("alk_list_to_exact", self.value(items))
            case ins.Compare(target=target, op=op, left=left, right=right) if left.kind is decimal:
                order = self.call("alk_exact_compare", self.value(left), self.value(right))
                self.temporaries[target.number] = self.b.icmp_signed(_COMPARE[op], order, ir.Constant(I64, 0))
            case ins.MathsFunction(target=target, name="abs", operand=operand) if operand.kind is decimal:
                self.temporaries[target.number] = self.call("alk_exact_abs", self.value(operand))
            case ins.MathsFunction(target=target, operand=operand) if decimal in (operand.kind, target.kind):
                # worked out the usual way, then kept exactly to its 15 digits
                number = self.value(operand)
                as_double = Temporary(-1, Kind.DECIMAL)
                self.temporaries[-1] = self.to_double(number) if operand.kind is decimal else self.b.sitofp(number, F64)
                _MODE["exact"] = False
                try:
                    self.step(ins.MathsFunction(Temporary(-2, Kind.DECIMAL), instruction.name, as_double,
                                                instruction.stop_message))
                finally:
                    _MODE["exact"] = True
                answer = self.temporaries.pop(-2)
                self.temporaries[target.number] = (self.call("alk_exact_from_double", answer)
                                                   if target.kind is decimal else answer)
            case ins.TextTool(target=target, tool=tool, operands=operands):
                helper = self.rt.helper(f"alk_{tool}")
                wanted = helper.function_type.args
                values = []
                for operand, kind in zip(operands, wanted):
                    value = self.value(operand)
                    if operand.kind is decimal and kind == F64:
                        value = self.to_double(value)
                    values.append(value)
                answer = self.b.call(helper, values)
                if target.kind is decimal and helper.function_type.return_type == F64:
                    answer = self.call("alk_exact_from_double", answer)
                self.temporaries[target.number] = answer
            case _:
                return False
        return True

    def step(self, instruction) -> None:
        if _MODE["exact"] and self.exact_step(instruction):
            return
        match instruction:
            case StoreName(name=name, operand=operand):
                self.b.store(self.value(operand), self.slot(name, operand.kind))
            case ShowValue(operand=operand, new_line=False):  # (text: the translator made it so)
                self.call("alk_out_text", self.value(operand))
            case ShowValue(operand=operand) if isinstance(operand.kind, ChoiceKind):
                self.call("alk_show_text", self.value(operand))
            case ShowValue(operand=operand) if isinstance(operand.kind, (ListKind, RecordKind, TableKind, VariantKind, OutsideKind,
                                                                         MaybeKind)):
                self.call("alk_show_text", value_text(self.rt, self.b, self.value(operand), operand.kind))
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
            case ins.ExactWhere(said=said):
                self.b.store(self.rt.text(said), self.rt.global_value("alk_exact_where", PTR))
            case ins.WholeOf(target=target, operand=operand, stop_message=message):
                value = self.value(operand)
                if value.type != F64:  # (an exact decimal)
                    value = self.to_double(value)
                fits = self.b.and_(self.b.fcmp_ordered(">=", value, ir.Constant(F64, -9223372036854775808.0)),
                                   self.b.fcmp_ordered("<", value, ir.Constant(F64, 9223372036854775808.0)))
                self.stop_unless(fits, message, value)  # (a number that isn't a number, nan, doesn't fit either)
                self.temporaries[target.number] = self.b.fptosi(value, I64)
            case ToDecimal(target=target, operand=operand):
                self.temporaries[target.number] = self.b.sitofp(self.value(operand), F64)
            case ToText(target=target, operand=operand) if operand.kind is Kind.YES_NO:
                self.temporaries[target.number] = self.b.select(
                    self.value(operand), self.rt.text("yes"), self.rt.text("no"))
            case ToText(target=target, operand=operand) if isinstance(operand.kind, (ListKind, RecordKind, TableKind, OutsideKind,
                                                                                     VariantKind, MaybeKind)):
                self.temporaries[target.number] = value_text(self.rt, self.b, self.value(operand), operand.kind)
            case ToText(target=target, operand=operand):
                self.temporaries[target.number] = self.call(_TEXT_HELPER[operand.kind], self.value(operand))
            case ins.MakeList(target=target, items=items):
                made = self.call("alk_list_new", ir.Constant(I64, len(items)))
                for item in items:
                    self.list_add(made, item, target.kind)
                self.temporaries[target.number] = made
            case ins.ListAdd(items=items, item=item):
                self.list_add(self.value(items), item, items.kind)
            case ins.Remove(container=container, item=item):
                found_in = self.value(container)
                keys = self.table_part(found_in, 0) if isinstance(container.kind, TableKind) else found_in
                at = self.call("alk_list_find", keys, self.encode(self.value(item), item.kind), _how(item.kind))
                self.call("alk_list_remove_at", keys, at)
                if isinstance(container.kind, TableKind):
                    self.call("alk_list_remove_at", self.table_part(found_in, 1), at)
            case ins.ListAddFirst(items=items, item=item):
                self.call("alk_list_push_front", self.value(items), self.encode(self.value(item), item.kind))
            case ins.TakeItem(target=target, items=items, which=which, field=field, stop_message=message):
                taken_from = self.value(items)
                length = self.call("alk_list_length", taken_from)
                self.stop_unless(self.b.icmp_signed(">", length, ir.Constant(I64, 0)), message)
                if which == "first":
                    at = ir.Constant(I64, 0)
                elif which == "last":
                    at = self.b.sub(length, ir.Constant(I64, 1))
                else:  # the item every other comes after (or before), in sorting order
                    at = self.b.call(_made_first_in_order(self.rt, items.kind.item, field, which == "largest"),
                                     [taken_from])
                bits = self.call("alk_list_get", taken_from, self.b.add(at, ir.Constant(I64, 1)), self.rt.text(""))
                self.temporaries[target.number] = self.decode(bits, target.kind)
                self.call("alk_list_remove_at", taken_from, at)
            case ins.ListLength(target=target, items=items):
                counted = self.value(items)
                if isinstance(items.kind, TableKind):
                    counted = self.table_part(counted, 0)
                self.temporaries[target.number] = self.tagged(
                    self.b.load(_field(self.b, counted, LENGTH), typ=I64), "list")
            case ins.MakeTable(target=target, entries=entries):
                made = self.call("alk_table_new")
                for key, value in entries:
                    self.table_put(made, key, value)
                self.temporaries[target.number] = made
            case ins.TablePut(table=table, key=key, value=value):
                self.table_put(self.value(table), key, value)
            case ins.TableKeys(target=target, table=table, values=values):
                part = self.table_part(self.value(table), 1 if values else 0)
                self.temporaries[target.number] = copy_value(self.rt, self.b, part, target.kind)
            case ins.TableGet(target=target, table=table, key=key, name=name):
                self.temporaries[target.number] = self.table_get(self.value(table), key, name, target.kind)
            case ins.TextLength(target=target, text=text):
                self.temporaries[target.number] = self.call("alk_text_length", self.value(text))
            case ins.ListItem(target=target, items=items, position=position, stop_message=""):
                memory = self.tagged(self.b.load(_field(self.b, self.value(items), ITEMS), typ=PTR), "list")
                at = self.b.sub(self.value(position), ir.Constant(I64, 1))  # known to be there
                bits = self.tagged(self.b.load(self.b.gep(memory, [at], source_etype=I64), typ=I64), "list item")
                self.temporaries[target.number] = self.decode(bits, target.kind)
            case ins.ListItem(target=target, items=items, position=position, stop_message=message):
                bits = self.call("alk_list_get", self.value(items), self.value(position), self.rt.text(message))
                self.temporaries[target.number] = self.decode(bits, target.kind)
            case ins.ListData(target=target, items=items):
                self.temporaries[target.number] = self.tagged(
                    self.b.load(_field(self.b, self.value(items), ITEMS), typ=PTR), "list")
            case ins.DataGet(target=target, data=data, position=position):
                at = self.b.sub(self.value(position), ir.Constant(I64, 1))
                bits = self.tagged(self.b.load(self.b.gep(self.value(data), [at], source_etype=I64), typ=I64),
                                   "list item")
                self.temporaries[target.number] = self.decode(bits, target.kind)
            case ins.DataPut(data=data, position=position, value=value):
                at = self.b.sub(self.value(position), ir.Constant(I64, 1))
                self.tagged(self.b.store(self.encode(self.value(value), value.kind),
                                         self.b.gep(self.value(data), [at], source_etype=I64)), "list item")
            case ins.Call(target=target, function=name, arguments=arguments):
                answer = self.b.call(self.functions[name], [self.value(a) for a in arguments])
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
            case ins.PatternMatch(target=target, text=text, dfa=dfa, find_all=find_all):
                table, accepting = _pattern_tables(self.rt, dfa)
                helper = "alk_pattern_find_all" if find_all else "alk_pattern_matches"
                self.temporaries[target.number] = self.call(helper, self.value(text), table, accepting)
            case ins.ExitProgram(code=code):
                value = self.value(code)
                # An exit code is 32 bits: 4294967296 was cut to 0, which says the program succeeded.
                fits = self.b.and_(self.b.icmp_signed(">=", value, ir.Constant(I64, -2147483648)),
                                   self.b.icmp_signed("<=", value, ir.Constant(I64, 4294967295)))
                self.stop_unless(fits, "%.0f can't be an exit code: they go from -2147483648 to 4294967295.",
                                 self.b.sitofp(value, F64))
                self.b.call(self.rt.outside_function("fflush", I32, [PTR]), [ir.Constant(PTR, None)])
                self.b.call(self.rt.outside_function("exit", VOID, [I32]), [self.b.trunc(self.value(code), I32)])
                self.b.unreachable()
                self.after_jump()
            case ins.Stop(message=message, value=value) if value is not None:
                self.call("alk_stop_with", self.rt.text(message), self.b.sitofp(self.value(value), F64))
                self.b.unreachable()
                self.after_jump()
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
            case ins.StartWork(target=target, steps=steps, own=own, given=given):
                every = _names_in(steps)
                names = sorted((n, k) for n, k in every.items() if n not in own)
                context = self.b.call(self.rt.outside_function("malloc", PTR, [I64]),
                                      [ir.Constant(I64, 8 * max(1, len(names) + len(given)))])
                for i, (name, kind) in enumerate(names):
                    self.b.store(self.slot(name, kind), self.b.gep(context, [ir.Constant(I64, i)], source_etype=I64))
                for i, (name, operand) in enumerate(given, start=len(names)):  # copied now: its first value
                    self.b.store(self.value(operand), self.b.gep(context, [ir.Constant(I64, i)], source_etype=I64))
                work = ir.Function(self.rt.module, ir.FunctionType(I32, [PTR]),
                                   name=self.rt.module.get_unique_name("together"))
                work.linkage = "internal"
                inside = _FunctionBuilder(self.rt, work, self.functions)
                inside.call("alk_thread_begin")
                for i, (name, kind) in enumerate(names):  # the same memory as the names here
                    inside.slots[name] = inside.b.load(
                        inside.b.gep(work.args[0], [ir.Constant(I64, i)], source_etype=I64), typ=PTR, name=name)
                    inside.kinds[name] = kind
                for i, (name, operand) in enumerate(given, start=len(names)):
                    first = inside.b.load(inside.b.gep(work.args[0], [ir.Constant(I64, i)], source_etype=I64),
                                          typ=machine_type(operand.kind))
                    inside.b.store(first, inside.slot(name, operand.kind))
                for step in steps:
                    inside.step(step)
                if not inside.b.block.is_terminated:
                    inside.call("alk_thread_done")
                    inside.b.ret(ir.Constant(I32, 0))
                self.temporaries[target.number] = self.call("alk_thread_start", work, context, ir.Constant(I64, 1))
            case ins.MachineCode(text=text, names=names, clobbers=clobbers):
                count = len(names)
                returns = VOID if count == 0 else I64 if count == 1 else ir.LiteralStructType([I64] * count)
                constraint = ",".join([*["=r"] * count, *map(str, range(count)),
                                       *(f"~{{{r}}}" for r in clobbers if r not in ("rsp", "rbp")),
                                       "~{dirflag}", "~{fpsr}", "~{flags}", "~{memory}"])
                code = _IntelAsm(ir.FunctionType(returns, [I64] * count), _ir_text(text), constraint, True)
                result = self.b.call(code, [self.value(NamedValue(n, Kind.WHOLE)) for n in names])
                for i, name in enumerate(names):
                    value = result if count == 1 else self.b.extract_value(result, i)
                    self.b.store(value, self.slot(name, Kind.WHOLE))
            case ins.CallBridge(target=target, symbol=symbol, arguments=arguments):
                self.bridge_call(target, symbol, arguments)
            case ins.CallC(target=target, function=function, arguments=arguments) if function.bridged:
                self.python_call(target, function, arguments)
            case ins.CallC(target=target, function=function, arguments=arguments):
                c_types = {"int": I32, "bool": I32, "long long": I64, "double": F64, "text": PTR, "void": VOID}
                # The C function itself (not Alankar's own version of it, as for puts), under its C name.
                symbol = {"abs": "llabs", "labs": "llabs"}.get(function.name, function.name)  # (whole numbers whole)
                outside = self.rt.c_function(symbol, c_types[function.returns], [c_types[p] for p in function.params])
                given = []
                for operand, c_type in zip(arguments, function.params):
                    value = self.value(operand)
                    if c_type == "int":  # it must fit in C's int, or C would see another number
                        fits = self.b.icmp_signed("==", self.b.sext(self.b.trunc(value, I32), I64), value)
                        self.stop_unless(fits, f"%.0f doesn't fit in what the C function '{function.name}' takes: "
                                               f"a C int, from -2147483648 to 2147483647.", self.b.sitofp(value, F64))
                        value = self.b.trunc(value, I32)
                    elif c_type == "bool":
                        value = self.b.zext(value, I32)
                    elif c_type == "double" and _MODE["exact"]:
                        value = self.to_double(value)
                    given.append(value)
                writes = function.library or function.name in ("puts", "putchar", "system")
                if writes and self.rt.target != "web":  # C's output and Alankar's, in the order they were made
                    self.call("alk_out_flush")
                answer = self.b.call(outside, given)
                if writes and self.rt.target != "web":
                    self.b.call(self.rt.c_function("fflush", I32, [PTR]), [ir.Constant(PTR, None)])
                if target is not None:
                    if function.returns == "int":
                        answer = self.b.sext(answer, I64)
                    elif function.returns == "bool":
                        answer = self.b.icmp_signed("!=", answer, ir.Constant(I32, 0))
                    elif function.returns == "double" and _MODE["exact"]:
                        answer = self.call("alk_exact_from_double", answer)
                    self.temporaries[target.number] = answer
            case ins.DebugLine(line=line, text=text, pause=pause):
                names = tuple((n, k) for n, k in self.kinds.items() if _debug_shows(n, k))
                if names:
                    with self.b.goto_entry_block():
                        self.b.position_at_start(self.main.entry_basic_block)
                        where = self.b.alloca(ir.ArrayType(PTR, len(names)))
                    for i, (name, _) in enumerate(names):
                        self.b.store(self.slots[name], self.b.gep(where, [ir.Constant(I32, 0), ir.Constant(I32, i)]))
                else:
                    where = ir.Constant(PTR, None)
                self.b.call(_debug_stop(self.rt, names), [ir.Constant(I64, line), self.rt.text(text),
                                                          ir.Constant(BOOL, int(pause)), where])
            case ins.ChannelSend(channel=channel, value=value):
                self.call("alk_channel_send", self.value(channel), self.encode(self.value(value), value.kind))
            case ins.ChannelTake(target=target, channel=None):
                self.temporaries[target.number] = self.decode(self.call("alk_channel_last"), target.kind)
            case ins.ChannelTake(target=target, channel=channel, message=message):
                taken = self.call("alk_channel_take", self.value(channel), self.rt.text(message))
                self.temporaries[target.number] = self.decode(taken, target.kind)
            case ins.ListPut(items=items, position=position, value=value, stop_message=message):
                if message:  # the same check as reading an item: the stop message if it isn't there
                    self.call("alk_list_get", self.value(items), self.value(position), self.rt.text(message))
                at = self.b.sub(self.value(position), ir.Constant(I64, 1))
                memory = self.tagged(self.b.load(_field(self.b, self.value(items), ITEMS), typ=PTR), "list")
                self.tagged(self.b.store(self.encode(self.value(value), value.kind),
                                         self.b.gep(memory, [at], source_etype=I64)), "list item")
            case ins.FinishWork(thread=thread):
                self.call("alk_thread_finish", self.value(thread))
            case ins.StartGenerator(target=target, function=name, arguments=arguments):
                values = [self.value(a) for a in arguments]
                pipe = self.call("alk_pipe_new")
                context = self.b.call(self.rt.outside_function("malloc", PTR, [I64]),
                                      [ir.Constant(I64, 8 * (len(values) + 1))])
                for i, value in enumerate([*values, pipe]):
                    self.b.store(value, self.b.gep(context, [ir.Constant(I64, i)], source_etype=I64))
                started = self.call("alk_thread_start", _generator_start(self.rt, self.functions[name]), context,
                                    ir.Constant(I64, 0))
                self.b.call(self.rt.outside_function("CloseHandle", I32, [PTR]), [started])
                self.temporaries[target.number] = pipe
            case ins.GiveEach(pipe=pipe, value=value):
                self.call("alk_pipe_give", self.value(pipe), self.encode(self.value(value), value.kind))
            case ins.PipeValue(target=target, pipe=pipe):
                self.temporaries[target.number] = self.decode(self.call("alk_pipe_value", self.value(pipe)),
                                                              target.kind)
            case ins.Wrap(target=target, operand=operand):
                self.temporaries[target.number] = _wrap(self.rt, self.b, self.value(operand), operand.kind)
            case ins.Unwrap(target=target, operand=operand):
                self.temporaries[target.number] = _unwrap(self.b, self.value(operand), target.kind)
            case ins.IsSomething(target=target, operand=operand):
                self.temporaries[target.number] = self.b.icmp_unsigned("!=", self.value(operand), ir.Constant(PTR, None))
            case ins.RecordTag(target=target, record=record):
                self.temporaries[target.number] = _record_tag(self.b, self.value(record))
            case ins.MakeRecord(target=target, values=values):
                record = _new_record(self.rt, self.b, target.kind)
                for index, value in enumerate(values):
                    self.b.store(self.encode(self.value(value), value.kind), self.field_slot(record, index))
                self.temporaries[target.number] = record
            case ins.GetField(target=target, record=record, index=index):
                field = f"field {record.kind}.{index}" if isinstance(record.kind, RecordKind) else None
                bits = self.b.load(self.field_slot(self.value(record), index), typ=I64)
                if field:
                    self.tagged(bits, field)
                self.temporaries[target.number] = self.decode(bits, target.kind)
            case ins.SetField(record=record, index=index, value=value):
                written = self.b.store(self.encode(self.value(value), value.kind),
                                       self.field_slot(self.value(record), index))
                if isinstance(record.kind, RecordKind):
                    self.tagged(written, f"field {record.kind}.{index}")
            case ins.ListSlice(target=target, items=items, first=first, last=last, stop_message=message):
                part = self.call("alk_list_slice", self.value(items), self.value(first), self.value(last),
                                 self.rt.text(message))
                if _is_container(target.kind.item):  # the items inside must not be shared either
                    part = copy_value(self.rt, self.b, part, target.kind)
                self.temporaries[target.number] = part
            case ins.SortList(target=target, items=items, field=field, largest_first=largest_first):
                copy = copy_value(self.rt, self.b, self.value(items), target.kind)
                if field is None:  # numbers, text, ...: equal ones are the same, so the fastest sort
                    from .pdqsort import made_pdqsort
                    sort = made_pdqsort(self.rt, _made_comparer(self.rt, target.kind.item, None, largest_first,
                                                                on_bits=True))
                else:  # records by a field: equal ones keep their order
                    sort = _made_sorter(self.rt, target.kind.item, field, largest_first)
                memory = self.b.load(self.b.gep(copy, [ir.Constant(I32, 0), ir.Constant(I32, 2)],
                                                source_etype=ir.LiteralStructType([I64, I64, PTR])), typ=PTR)
                self.b.call(sort, [memory, self.call("alk_list_length", copy)])
                self.temporaries[target.number] = copy
            case ins.TestResult(passed=passed, description=description, detail=detail, reason_failed=reason_failed):
                if reason_failed:
                    detail_text = self.b.call(self.rt.helper("alk_failure_message"), [])
                    self.call("alk_clear_failure")
                elif detail is not None:
                    detail_text = self.value(detail)
                else:
                    detail_text = ir.Constant(PTR, None)
                self.call("alk_test_result", ir.Constant(ir.IntType(1), int(passed)), self.rt.text(description), detail_text)
            case ins.TestSummary():
                self.exit_code = self.call("alk_test_summary")
            case ins.FunctionAddress(target=target, name=name):
                self.temporaries[target.number] = self.functions[name]
            case ins.Keep(target=target, operand=operand):
                self.temporaries[target.number] = keep_value(self.rt, self.b, self.value(operand), operand.kind)
            case ins.ToJson(target=target, operand=operand):
                self.temporaries[target.number] = value_json(self.rt, self.b, self.value(operand), operand.kind)
            case ins.CountItems(target=target, items=items):
                self.temporaries[target.number] = self.call("alk_count_items", self.value(items), _how(target.kind.key))
            case ins.Position(target=target, items=items, item=item):
                at = self.call("alk_list_find", self.value(items), self.encode(self.value(item), item.kind), _how(item.kind))
                self.temporaries[target.number] = self.b.add(at, ir.Constant(I64, 1))  # -1 (not there) becomes 0
            case ins.CopyRecord(target=target, record=record):
                self.temporaries[target.number] = copy_value(self.rt, self.b, self.value(record), target.kind)
            case ins.CopyList(target=target, items=items):
                self.temporaries[target.number] = copy_value(self.rt, self.b, self.value(items), target.kind)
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
                    if isinstance(container.kind, TableKind):
                        inside = self.table_part(inside, 0)
                    answer = self.call("alk_list_contains", inside, self.encode(looked_for, item.kind), _how(item.kind))
                self.temporaries[target.number] = answer
            case ins.MathsFunction(target=target, name=name, operand=operand, stop_message=message):
                number = self.value(operand)
                if name == "abs" and operand.kind is Kind.WHOLE:
                    answer = self.b.select(self.b.icmp_signed("<", number, ir.Constant(I64, 0)), self.b.neg(number), number)
                else:
                    if name == "sqrt":
                        self.stop_unless(self.b.fcmp_ordered(">=", number, ir.Constant(F64, 0)), message, number)
                    elif name in ("ln", "log10"):
                        self.stop_unless(self.b.fcmp_ordered(">", number, ir.Constant(F64, 0)), message, number)
                    c_name = {"ln": "log", "abs": "fabs"}.get(name, name)
                    answer = self.b.call(self.rt.outside_function(c_name, F64, [F64]), [number])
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
                extra = [ir.Constant(I64, int(self.rt.strict))] if target.kind is Kind.DECIMAL else []
                self.temporaries[target.number] = self.call(_ASK_HELPER[target.kind], self.value(prompt), *extra)
            case _:
                raise TypeError(f"Back end has no rule for {instruction}")


# --- Code made for each kind of container ------------------------------------------
# Writing a value as text, and copying it, depend on its whole kind (a list of records holding
# lists, ...), so a small function is made for each kind a program uses, once.

def check_machine_code(program: InstructionList) -> None:
    """Assemble each 'run these machine instructions:' block by itself first, in another process: LLVM ends the
    process it runs in when an instruction is wrong, so a mistake there must not reach this one."""
    import subprocess
    import sys
    from ..errors import AlankarError

    def blocks(steps):
        for step in steps:
            if isinstance(step, ins.MachineCode):
                yield step
            elif isinstance(step, ins.StartWork):
                yield from blocks(step.steps)

    for block in blocks(program.instructions + [i for f in program.functions for i in f.instructions]):
        module = ir.Module()
        module.triple = llvm.get_process_triple()
        count = len(block.names)
        returns = VOID if count == 0 else I64 if count == 1 else ir.LiteralStructType([I64] * count)
        fn = ir.Function(module, ir.FunctionType(returns, [I64] * count), "check")
        b = ir.IRBuilder(fn.append_basic_block())
        constraint = ",".join([*["=r"] * count, *map(str, range(count)),
                               *(f"~{{{r}}}" for r in block.clobbers if r not in ("rsp", "rbp"))])
        result = b.call(_IntelAsm(ir.FunctionType(returns, [I64] * count), _ir_text(block.text), constraint, True),
                        list(fn.args))
        b.ret_void() if count == 0 else b.ret(result)
        script = ("import sys\nfrom llvmlite import binding as llvm\nllvm.initialize_native_target()\n"
                  "llvm.initialize_native_asmprinter()\nllvm.initialize_native_asmparser()\n"
                  "m = llvm.parse_assembly(sys.stdin.read())\n"
                  "llvm.Target.from_triple(m.triple).create_target_machine(reloc='default', "
                  "codemodel='default').emit_object(m)\n")
        done = subprocess.run([sys.executable, "-c", script], input=str(module), capture_output=True, text=True)
        if done.returncode == 0:
            continue
        said = (done.stderr + done.stdout).strip().splitlines()
        first = next((s for s in said if "<inline asm>" in s), said[0] if said else "it can't be assembled")
        why, number = first, None
        if "<inline asm>:" in first:
            place, _, why = first.partition("<inline asm>:")[2].partition(": ")
            at = int(place.split(":")[0]) - 2  # (LLVM counts a line of its own before the first)
            if 0 <= at < len(block.lines):
                number, text = block.lines[at]
        written = f"Line {number}: '{text}'. " if number else ""
        raise AlankarError(f"{written}The processor can't run this: {why.strip()}.", at=block.header,
                           why="Machine instructions are x86-64 assembly, written the way Intel writes it "
                               "(mov rax, 5).",
                           fix="Check the instruction's name and what it is given.")


class _IntelAsm(ir.InlineAsm):
    """Inline assembly written the way Intel writes it (mov rax, 5), as people usually read it."""

    def descr(self, buf):
        buf.append(f'asm sideeffect inteldialect "{self.asm}", "{self.constraint}"')


def _ir_text(text: str) -> str:
    """Text as it is written inside quotes in LLVM IR."""
    return "".join(c if c.isprintable() and c not in '"\\' else f"\\{ord(c):02X}" for c in text)


def alias_tag(rt: Runtime, what: str):
    """LLVM's type-based alias information ("TBAA"): a tag saying which kind of memory a load or store is for.
    Memory with one tag is never memory with another, so LLVM knows, for example, that changing a planet's
    speed can't change where the list keeps its planets, and needn't read that again. The tags:
      "list"            a list's own fields (its length, and where its items are)
      "list item"       the 8 bytes of one item of a list
      "field T.i"       field i of records of kind T (each field of each kind of record has its own)
    Loads and stores without a tag (in the runtime's helpers: copying, showing, sorting, ...) may be any of
    them, so LLVM stays careful with those."""
    tags = rt.__dict__.setdefault("alias_tags", {})
    if what not in tags:
        module = rt.module
        if "root" not in tags:
            tags["root"] = module.add_metadata([ir.MetaDataString(module, "Alankar memory")])
        kind = module.add_metadata([ir.MetaDataString(module, what), tags["root"], ir.Constant(I64, 0)])
        tags[what] = module.add_metadata([kind, kind, ir.Constant(I64, 0)])
    return tags[what]


def _debug_shows(name: str, kind) -> bool:
    """Does the debugger show this name? (Not the program's own hidden ones, nor sentences.)"""
    return "." not in name and " " not in name and kind is not Kind.NOTHING and not isinstance(kind, SentenceKind)


def _debug_report(rt: Runtime, names: tuple) -> ir.Function:
    """report(slots, wanted): shows the value of each of these names (or only the one called wanted)."""
    reports = rt.__dict__.setdefault("debug_reports", {})
    if names in reports:
        return reports[names]
    from ..runtime.emit import Emit
    fn = ir.Function(rt.module, ir.FunctionType(VOID, [PTR, PTR]), name=rt.module.get_unique_name("debug.report"))
    fn.linkage = "internal"
    e = Emit(rt, fn)
    slots, wanted = fn.args
    for i, (name, kind) in enumerate(names):
        asked = e.var(BOOL, e.b.icmp_unsigned("==", wanted, ir.Constant(PTR, None)))
        with e.when(e.b.not_(e.get(asked))):
            same = e.outside("_stricmp", I32, [PTR, PTR], wanted, rt.text(name))
            e.set(asked, e.b.icmp_signed("==", same, ir.Constant(I32, 0)))
        with e.when(e.get(asked)):
            where = e.b.load(e.b.gep(slots, [ir.Constant(I64, i)], source_etype=PTR), typ=PTR)
            value = e.b.load(where, typ=machine_type(kind))
            text = e.var(PTR, rt.text("nothing yet"))
            if machine_type(kind) is PTR:
                with e.when(e.b.icmp_unsigned("!=", value, ir.Constant(PTR, None))):
                    e.set(text, value_text(rt, e.b, value, kind))
            else:
                e.set(text, value_text(rt, e.b, value, kind))
            e.helper("alk_debug_value", rt.text(name), rt.text(str(kind)), e.get(text))
    e.ret()
    reports[names] = fn
    return fn


def _debug_stop(rt: Runtime, names: tuple) -> ir.Function:
    """stop(line, text, pause, slots): before a line, pause if the debugger should, showing these names' values
    whenever they are asked for (see alankar/runtime/debug.py)."""
    stops = rt.__dict__.setdefault("debug_stops", {})
    if names in stops:
        return stops[names]
    from ..runtime.debug import ALL
    from ..runtime.emit import Emit
    report = _debug_report(rt, names)
    fn = ir.Function(rt.module, ir.FunctionType(VOID, [I64, PTR, BOOL, PTR]), name=rt.module.get_unique_name("debug.stop"))
    fn.linkage = "internal"
    e = Emit(rt, fn)
    line, text, pause, slots = fn.args
    wanted = e.var(PTR, e.helper("alk_debug_line", line, text, pause))

    def answer() -> None:
        everything = e.b.icmp_signed("==", e.outside("strcmp", I32, [PTR, PTR], e.get(wanted), rt.text(ALL)),
                                     ir.Constant(I32, 0))
        e.b.call(report, [slots, e.b.select(everything, ir.Constant(PTR, None), e.get(wanted))])
        e.set(wanted, e.helper("alk_debug_answered", e.get(wanted)))

    e.loop(lambda: e.b.icmp_unsigned("!=", e.get(wanted), ir.Constant(PTR, None)), answer)
    e.ret()
    stops[names] = fn
    return fn


def _names_in(steps) -> dict:
    """Every name these instructions use or give a value, with its kind (steps inside included)."""
    found: dict = {}

    def visit(thing) -> None:
        if isinstance(thing, (NamedValue, Place)):
            found.setdefault(thing.name, thing.kind)
        elif isinstance(thing, StoreName):
            found.setdefault(thing.name, thing.operand.kind)
            visit(thing.operand)
        elif isinstance(thing, (tuple, list)):
            for one in thing:
                visit(one)
        elif hasattr(thing, "__dataclass_fields__") and not isinstance(thing, (Constant, Temporary)):
            for field in thing.__dataclass_fields__:
                visit(getattr(thing, field))

    visit(steps)
    return found


def _generator_start(rt: Runtime, sentence: ir.Function) -> ir.Function:
    """What a generator's thread runs: wait to be asked, run the sentence's steps (each 'give each' hands an
    answer over through the pipe), then say there are no more answers, and whether it failed."""
    name = "start." + sentence.name
    if name in rt.module.globals:
        return rt.module.globals[name]
    fn = ir.Function(rt.module, ir.FunctionType(I32, [PTR]), name=name)
    fn.linkage = "internal"
    b = ir.IRBuilder(fn.append_basic_block())
    context = fn.args[0]
    types = sentence.function_type.args
    values = [b.load(b.gep(context, [ir.Constant(I64, i)], source_etype=I64), typ=t) for i, t in enumerate(types)]
    pipe = values[-1]
    b.call(rt.helper("alk_pipe_wait_asked"), [pipe])
    b.call(sentence, values)
    failed = b.call(rt.helper("alk_failed"), [])
    message = b.select(failed, b.call(rt.helper("alk_failure_message"), []), ir.Constant(PTR, None))
    b.call(rt.helper("alk_pipe_end"), [pipe, message])
    b.ret(ir.Constant(I32, 0))
    return fn


def _pattern_tables(rt: Runtime, dfa) -> tuple[ir.Value, ir.Value]:
    """The pattern's table of states, kept once in the program however often it is used."""
    cache = rt.__dict__.setdefault("pattern_tables", {})
    if dfa not in cache:
        made = []
        for values, kind in ((dfa.next, I32), (tuple(int(a) for a in dfa.accepting), ir.IntType(8))):
            array = ir.ArrayType(kind, len(values))
            gv = ir.GlobalVariable(rt.module, array, name=rt.module.get_unique_name("pattern"))
            gv.global_constant = True
            gv.linkage = "private"
            gv.initializer = ir.Constant(array, list(values))
            gv.type = PTR
            made.append(gv)
        cache[dfa] = tuple(made)
    return cache[dfa]


def _is_container(kind) -> bool:
    return isinstance(kind, (ListKind, RecordKind, TableKind, VariantKind, MaybeKind))


def _held_directly(kind) -> bool:
    """Is a value of this kind kept as a pointer already (so 'may be nothing' is just an empty pointer)?"""
    return _is_container(kind) or kind in (Kind.TEXT, Kind.COMPLEX, Kind.HUGE) or isinstance(kind, (ChoiceKind,
                                                                                               ChannelKind, OutsideKind))


def _huge_constant(rt: Runtime, number: int) -> ir.Value:
    """A huge whole number written in the program: its sign and groups of digits, kept once."""
    from ..runtime.huge import huge_slots
    cache = rt.__dict__.setdefault("huge_constants", {})
    if number not in cache:
        slots = huge_slots(number) + [0]
        array = ir.ArrayType(I64, len(slots))
        gv = ir.GlobalVariable(rt.module, array, name=rt.module.get_unique_name("huge"))
        gv.global_constant = True
        gv.linkage = "private"
        gv.initializer = ir.Constant(array, slots)
        gv.type = PTR
        cache[number] = gv
    return cache[number]


def _complex_constant(rt: Runtime, number: complex) -> ir.Value:
    """A complex number written in the program: its two parts, kept once."""
    cache = rt.__dict__.setdefault("complex_constants", {})
    if number not in cache:
        pair = ir.ArrayType(F64, 2)
        gv = ir.GlobalVariable(rt.module, pair, name=rt.module.get_unique_name("complex"))
        gv.global_constant = True
        gv.linkage = "private"
        gv.initializer = ir.Constant(pair, [number.real, number.imag])
        gv.type = PTR
        cache[number] = gv
    return cache[number]


def _wrap(rt: Runtime, b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    """A value kept where it may be nothing: a pointer as it is; a number in an 8-byte box of its own."""
    if _held_directly(kind):
        return value
    box = b.call(rt.outside_function("malloc", PTR, [I64]), [ir.Constant(I64, 8)])
    b.store(_encode(b, value, kind), box)
    return box


def _unwrap(b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    if _held_directly(kind):
        return value
    return _decode(b, b.load(value, typ=I64), kind)


def _encode(b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    if _held_directly(kind):
        return b.ptrtoint(value, I64)
    if kind is Kind.DECIMAL and _MODE["exact"]:
        return value
    if kind is Kind.DECIMAL:
        return b.bitcast(value, I64)
    if kind is Kind.YES_NO:
        return b.zext(value, I64)
    return value


def _maybe(rt: Runtime, fn: ir.Function, kind: MaybeKind, when_nothing, otherwise) -> None:
    """A function over a value that may be nothing: when_nothing(b) for nothing, else otherwise(b, value)."""
    entry, nothing, something = (fn.append_basic_block(n) for n in ("entry", "nothing", "something"))
    b = ir.IRBuilder(entry)
    b.cbranch(b.icmp_unsigned("==", fn.args[0], ir.Constant(PTR, None)), nothing, something)
    b.position_at_end(nothing)
    b.ret(when_nothing(b))
    b.position_at_end(something)
    b.ret(otherwise(b, _unwrap(b, fn.args[0], kind.inner)))


def _new_record(rt: Runtime, b: ir.IRBuilder, kind: RecordKind) -> ir.Value:
    """Room for a record's fields, 8 bytes each. One kind of a variant (a circle) also keeps its tag, in the
    8 bytes just before its first field, so any shape can be asked which kind it is."""
    malloc = rt.outside_function("malloc", PTR, [I64])
    if kind.tag is None:
        return b.call(malloc, [ir.Constant(I64, 8 * max(1, len(kind.fields)))])
    memory = b.call(malloc, [ir.Constant(I64, 8 * (len(kind.fields) + 1))])
    b.store(ir.Constant(I64, kind.tag), memory)
    return b.gep(memory, [ir.Constant(I64, 1)], source_etype=I64)


def _record_tag(b: ir.IRBuilder, record: ir.Value) -> ir.Value:
    return b.load(b.gep(record, [ir.Constant(I64, -1)], source_etype=I64), typ=I64)


def _by_kind(rt: Runtime, fn: ir.Function, kind: VariantKind, make) -> None:
    """A function over any kind of a variant: it asks which kind the value is and does make(b, value, option)."""
    entry = fn.append_basic_block("entry")
    b = ir.IRBuilder(entry)
    tag = _record_tag(b, fn.args[0])
    for option in kind.options:
        this, other = fn.append_basic_block(option.type_name), fn.append_basic_block("other")
        b.cbranch(b.icmp_signed("==", tag, ir.Constant(I64, option.tag)), this, other)
        b.position_at_end(this)
        b.ret(make(b, fn.args[0], option))
        b.position_at_end(other)
    b.ret(make(b, fn.args[0], kind.options[-1]))  # never reached: every value is one of its kinds


def _how(kind) -> ir.Constant:
    """How two items of this kind are compared: 0 their 8 bytes, 1 as decimals, 2 as text."""
    if kind is Kind.DECIMAL and _MODE["exact"]:
        return ir.Constant(I64, 3)  # exactly: 0.10 is 0.1
    return ir.Constant(I64, 1 if kind is Kind.DECIMAL else 2 if kind is Kind.TEXT or isinstance(kind, ChoiceKind) else 0)


def _decode(b: ir.IRBuilder, bits: ir.Value, kind) -> ir.Value:
    if _held_directly(kind):
        return b.inttoptr(bits, PTR)
    if kind is Kind.DECIMAL and _MODE["exact"]:
        return bits
    if kind is Kind.DECIMAL:
        return b.bitcast(bits, F64)
    if kind is Kind.YES_NO:
        return b.trunc(bits, BOOL)
    return bits


def _made_once(rt: Runtime, what: str, kind, make) -> ir.Function:
    cache = rt.__dict__.setdefault("made_for_kinds", {})
    key = (what, repr(kind))
    if key not in cache:
        fn = ir.Function(rt.module, ir.FunctionType(PTR, [PTR]), name=rt.module.get_unique_name(what))
        fn.linkage = "internal"
        cache[key] = fn  # before making it, so a kind that holds itself can't loop
        make(fn)
    return cache[key]


def value_text(rt: Runtime, b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    """A value written as text, the way 'show' writes it."""
    if kind is Kind.TEXT or isinstance(kind, ChoiceKind):
        return value
    if kind is Kind.WHOLE:
        return b.call(rt.helper("alk_whole_to_text"), [value])
    if kind is Kind.DECIMAL and _MODE["exact"]:
        return b.call(rt.helper("alk_exact_text"), [value])
    if kind is Kind.DECIMAL:
        return b.call(rt.helper("alk_decimal_to_text"), [value])
    if kind is Kind.YES_NO:
        return b.select(value, rt.text("yes"), rt.text("no"))
    if kind is Kind.HUGE:  # its digits (as JSON too: a number)
        return b.call(rt.helper("alk_huge_text"), [value])
    if kind is Kind.COMPLEX:
        return b.call(rt.helper("alk_complex_text"), [value])
    if kind is Kind.DATE:
        return b.call(rt.helper("alk_date_text"), [value])
    if isinstance(kind, MatrixKind):  # one row per line
        return b.call(rt.helper("alk_matrix_text"), [value, ir.Constant(I64, int(kind.number is Kind.DECIMAL))])
    if isinstance(kind, ListKind):
        return b.call(_made_once(rt, "list_text", kind, lambda fn: _make_list_text(rt, fn, kind)), [value])
    if isinstance(kind, RecordKind):
        return b.call(_made_once(rt, "record_text", kind, lambda fn: _make_record_text(rt, fn, kind)), [value])
    if isinstance(kind, VariantKind):
        return b.call(_made_once(rt, "variant_text", kind, lambda fn: _by_kind(
            rt, fn, kind, lambda b, v, option: value_text(rt, b, v, option))), [value])
    if isinstance(kind, MaybeKind):
        return b.call(_made_once(rt, "maybe_text", kind, lambda fn: _maybe(
            rt, fn, kind, lambda b: rt.text("nothing"), lambda b, v: value_text(rt, b, v, kind.inner))), [value])
    if isinstance(kind, TableKind):
        return b.call(_made_once(rt, "table_text", kind, lambda fn: _make_table_text(rt, fn, kind)), [value])
    if isinstance(kind, ChannelKind):
        return rt.text("a channel")
    if isinstance(kind, OutsideKind):  # what its owner (Python, LibTorch) says it is
        from ..bridges.outside import text_function
        writer = rt.c_function(text_function(kind), PTR, [PTR, PTR])
        return b.call(writer, [value, rt.outside_function("malloc", PTR, [I64])])
    if kind is Kind.NOTHING:  # the items of an empty table or list: there are none to write
        return rt.text("nothing")
    raise TypeError(f"no text for {kind}")


def _build(rt: Runtime, b: ir.IRBuilder, builder: ir.Value, *pieces: ir.Value) -> None:
    """Add pieces of text to a text builder (alk_build_new): no copying of what is there already."""
    for piece in pieces:
        b.call(rt.helper("alk_build_add"), [builder, piece])


def _table_part(b: ir.IRBuilder, table: ir.Value, which: int) -> ir.Value:
    return b.load(b.gep(table, [ir.Constant(I64, which)], source_etype=PTR), typ=PTR)


def _make_table_text(rt: Runtime, fn: ir.Function, kind: TableKind) -> None:
    """'pen: 15, book: 120', or 'an empty table'."""
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    written = b.call(rt.helper("alk_build_new"), [])
    values = _table_part(b, fn.args[0], 1)

    def step(b, bits, at):
        key = value_text(rt, b, _decode(b, bits, kind.key), kind.key)
        value_bits = b.call(rt.helper("alk_list_get"), [values, b.add(at, ir.Constant(I64, 1)), rt.text("")])
        value = value_text(rt, b, _decode(b, value_bits, kind.value), kind.value)
        first = b.icmp_signed("==", at, ir.Constant(I64, 0))
        _build(rt, b, written, b.select(first, rt.text(""), rt.text(", ")), key, rt.text(": "), value)

    def finish(b, length):
        b.ret(b.select(b.icmp_signed("==", length, ir.Constant(I64, 0)), rt.text("an empty table"),
                       b.call(rt.helper("alk_build_text"), [written])))

    _each_item(rt, fn, _table_part(b, fn.args[0], 0), step, finish)
    b.branch(fn.blocks[1])


def value_json(rt: Runtime, b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    """A value written as JSON: {"name": "Asha", "age": 20}."""
    if kind is Kind.TEXT or isinstance(kind, ChoiceKind):
        return b.call(rt.helper("alk_json_text"), [value])
    if kind is Kind.YES_NO:
        return b.select(value, rt.text("true"), rt.text("false"))
    if kind is Kind.HUGE:  # its digits (as JSON too: a number)
        return b.call(rt.helper("alk_huge_text"), [value])
    if kind is Kind.COMPLEX:  # "3 + 4i", as text
        return b.call(rt.helper("alk_json_text"), [b.call(rt.helper("alk_complex_text"), [value])])
    if kind is Kind.DATE:
        return b.call(rt.helper("alk_date_json"), [value])
    if kind in (Kind.WHOLE, Kind.DECIMAL):
        return value_text(rt, b, value, kind)
    if isinstance(kind, ListKind):
        return b.call(_made_once(rt, "list_json", kind, lambda fn: _make_list_json(rt, fn, kind)), [value])
    if isinstance(kind, RecordKind):
        return b.call(_made_once(rt, "record_json", kind, lambda fn: _make_record_json(rt, fn, kind)), [value])
    if isinstance(kind, VariantKind):
        return b.call(_made_once(rt, "variant_json", kind, lambda fn: _by_kind(
            rt, fn, kind, lambda b, v, option: value_json(rt, b, v, option))), [value])
    if isinstance(kind, MaybeKind):
        return b.call(_made_once(rt, "maybe_json", kind, lambda fn: _maybe(
            rt, fn, kind, lambda b: rt.text("null"), lambda b, v: value_json(rt, b, v, kind.inner))), [value])
    if isinstance(kind, TableKind):
        return b.call(_made_once(rt, "table_json", kind, lambda fn: _make_table_json(rt, fn, kind)), [value])
    if kind is Kind.NOTHING:  # the items of an empty table or list: there are none to write
        return rt.text("null")
    raise TypeError(f"no JSON for {kind}")


def _json_pieces(rt: Runtime, fn: ir.Function, items: ir.Value, open_: str, close: str, piece) -> None:
    """open_ + piece(item) for each item, separated by ', ' + close."""
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    written = b.call(rt.helper("alk_build_new"), [])
    _build(rt, b, written, rt.text(open_))

    def step(b, bits, at):
        first = b.icmp_signed("==", at, ir.Constant(I64, 0))
        _build(rt, b, written, b.select(first, rt.text(""), rt.text(", ")), piece(b, bits, at))

    def finish(b, length):
        _build(rt, b, written, rt.text(close))
        b.ret(b.call(rt.helper("alk_build_text"), [written]))

    loop_starts = len(fn.blocks)  # the first block _each_item makes (a caller may have made blocks before ours)
    _each_item(rt, fn, items, step, finish)
    b.branch(fn.blocks[loop_starts])


def _make_list_json(rt: Runtime, fn: ir.Function, kind: ListKind) -> None:
    item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
    _json_pieces(rt, fn, fn.args[0], "[", "]", lambda b, bits, at: value_json(rt, b, _decode(b, bits, item), item))


def _make_record_json(rt: Runtime, fn: ir.Function, kind: RecordKind) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    written = b.call(rt.helper("alk_build_new"), [])
    start = "{"
    if kind.tag is not None:  # one kind of a variant says which: {"kind": "circle", "radius": 2}
        start = '{"kind": "' + kind.type_name + '"' + (", " if kind.fields else "")
    _build(rt, b, written, rt.text(start))
    for index, (field, field_kind) in enumerate(kind.fields):
        bits = b.load(_record_slot(b, fn.args[0], index), typ=I64)
        part = value_json(rt, b, _decode(b, bits, field_kind), field_kind)
        _build(rt, b, written, rt.text((", " if index else "") + f'"{field}": '), part)
    _build(rt, b, written, rt.text("}"))
    b.ret(b.call(rt.helper("alk_build_text"), [written]))


def _make_table_json(rt: Runtime, fn: ir.Function, kind: TableKind) -> None:
    """{"pen": 15}: keys are always written as JSON text."""
    start_block = fn.append_basic_block("prepare")
    b = ir.IRBuilder(start_block)
    values = _table_part(b, fn.args[0], 1)
    keys = _table_part(b, fn.args[0], 0)
    join = rt.helper("alk_join")

    def piece(b, bits, at):
        key = value_text(rt, b, _decode(b, bits, kind.key), kind.key)
        value_bits = b.call(rt.helper("alk_list_get"), [values, b.add(at, ir.Constant(I64, 1)), rt.text("")])
        value = value_json(rt, b, _decode(b, value_bits, kind.value), kind.value)
        return b.call(join, [b.call(join, [b.call(rt.helper("alk_json_text"), [key]), rt.text(": ")]), value])

    _json_pieces(rt, fn, keys, "{", "}", piece)
    b.branch(fn.blocks[1])


def _make_list_text(rt: Runtime, fn: ir.Function, kind: ListKind) -> None:
    """'1, 2, 3'; a list inside a list in brackets: '(1, 2), (3, 4)'; records one per line; or 'an empty list'."""
    item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
    gap = "\n" if isinstance(item, (RecordKind, VariantKind)) else ", "
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    written = b.call(rt.helper("alk_build_new"), [])

    def step(b, bits, at):
        text = value_text(rt, b, _decode(b, bits, item), item)
        first = b.icmp_signed("==", at, ir.Constant(I64, 0))
        before = b.select(first, rt.text(""), rt.text(gap))
        if isinstance(item, ListKind):
            _build(rt, b, written, before, rt.text("("), text, rt.text(")"))
        else:
            _build(rt, b, written, before, text)

    def finish(b, length):
        b.ret(b.select(b.icmp_signed("==", length, ir.Constant(I64, 0)), rt.text("an empty set" if kind.unique else "an empty list"),
                       b.call(rt.helper("alk_build_text"), [written])))

    _each_item(rt, fn, fn.args[0], step, finish)
    b.branch(fn.blocks[1])


def _record_slot(b: ir.IRBuilder, record: ir.Value, index: int) -> ir.Value:
    return b.gep(record, [ir.Constant(I64, index)], source_etype=I64)


def _make_record_text(rt: Runtime, fn: ir.Function, kind: RecordKind) -> None:
    """'a person with name Asha and age 20'."""
    b = ir.IRBuilder(fn.append_basic_block())
    join = rt.helper("alk_join")
    article = "an" if kind.type_name[:1] in "aeiou" else "a"
    text = rt.text(f"{article} {kind.type_name}" + (" with " if kind.fields else ""))
    for index, (field, field_kind) in enumerate(kind.fields):
        bits = b.load(_record_slot(b, fn.args[0], index), typ=I64)
        part = value_text(rt, b, _decode(b, bits, field_kind), field_kind)
        text = b.call(join, [b.call(join, [text, rt.text((" and " if index else "") + field + " ")]), part])
    b.ret(text)


def _made_sorter(rt: Runtime, item, field: int | None, largest_first: bool) -> ir.Function:
    """sort(memory, count): puts a list's 8-byte items in order, with the comparison built in (so LLVM can
    inline it, unlike qsort's function pointer). A merge sort: equal items keep their order, and it takes the
    same time whatever order the items start in. Short runs are put in order first by insertion."""
    cache = rt.__dict__.setdefault("made_for_kinds", {})
    key = ("sort", repr(item), field, largest_first)
    if key in cache:
        return cache[key]
    from ..runtime.emit import Emit
    fn = ir.Function(rt.module, ir.FunctionType(VOID, [PTR, I64]), name=rt.module.get_unique_name("sort"))
    fn.linkage = "internal"
    cache[key] = fn
    e = Emit(rt, fn)
    memory, count = fn.args
    compare = _made_comparer(rt, item, field, largest_first, on_bits=True)
    before = lambda a, b: e.b.icmp_signed("<", e.b.call(compare, [a, b]), ir.Constant(I32, 0))
    load = lambda where, at: e.load(where, at)
    smaller = lambda a, b: e.b.select(e.b.icmp_signed("<", a, b), a, b)
    run = 24
    with e.when(e.b.icmp_signed("<", count, e.c(2))):
        e.ret()
    # 1. each run of `run` items, in order by insertion
    start = e.var(I64, 0)
    def runs():
        end = smaller(e.b.add(e.get(start), e.c(run)), count)
        with e.counting(e.b.add(e.get(start), e.c(1)), end) as i:
            held = e.var(I64, load(memory, i))
            j = e.var(I64, i)
            def moving():
                inside = e.b.icmp_signed(">", e.get(j), e.get(start))
                # (both sides are worked out: the item looked at must be in the list even when j is at the start)
                previous = e.b.select(inside, e.b.sub(e.get(j), e.c(1)), e.get(start))
                return e.b.and_(inside, before(e.get(held), load(memory, previous)))
            def move():
                e.store(load(memory, e.b.sub(e.get(j), e.c(1))), memory, e.get(j))
                e.add_to(j, -1)
            e.loop(moving, move)
            e.store(e.get(held), memory, e.get(j))
        e.add_to(start, run)
    e.loop(lambda: e.b.icmp_signed("<", e.get(start), count), runs)
    with e.when(e.b.icmp_signed("<=", count, e.c(run))):
        e.ret()
    # 2. merge runs of twice the width, back and forth between the list and a second piece of memory
    spare = e.malloc(e.b.mul(count, e.c(8)))
    source, target = e.var(PTR, memory), e.var(PTR, spare)
    width = e.var(I64, run)
    def one_width():
        left = e.var(I64, 0)
        def merge():
            src, dst = e.get(source), e.get(target)
            middle = smaller(e.b.add(e.get(left), e.get(width)), count)
            right = smaller(e.b.add(e.get(left), e.b.mul(e.get(width), e.c(2))), count)
            i, j, k = e.var(I64, e.get(left)), e.var(I64, middle), e.var(I64, e.get(left))
            def both():
                return e.b.and_(e.b.icmp_signed("<", e.get(i), middle), e.b.icmp_signed("<", e.get(j), right))
            def take():
                a, b = load(src, e.get(i)), load(src, e.get(j))
                from_right = before(b, a)  # only when strictly before: equal items keep their order
                e.store(e.b.select(from_right, b, a), dst, e.get(k))
                e.set(j, e.b.add(e.get(j), e.b.zext(from_right, I64)))
                e.set(i, e.b.add(e.get(i), e.b.zext(e.b.not_(from_right), I64)))
                e.add_to(k)
            e.loop(both, take)
            rest = lambda frm, end: e.outside("memcpy", PTR, [PTR, PTR, I64], e.at(dst, e.get(k)), e.at(src, frm),
                                              e.b.mul(e.b.sub(end, frm), e.c(8)))
            rest(e.get(i), middle)
            e.set(k, e.b.add(e.get(k), e.b.sub(middle, e.get(i))))
            rest(e.get(j), right)
            e.set(left, e.b.add(e.get(left), e.b.mul(e.get(width), e.c(2))))
        e.loop(lambda: e.b.icmp_signed("<", e.get(left), count), merge)
        held = e.get(source)
        e.set(source, e.get(target))
        e.set(target, held)
        e.set(width, e.b.mul(e.get(width), e.c(2)))
    e.loop(lambda: e.b.icmp_signed("<", e.get(width), count), one_width)
    with e.when(e.b.icmp_unsigned("!=", e.get(source), memory)):
        e.outside("memcpy", PTR, [PTR, PTR, I64], memory, e.get(source), e.b.mul(count, e.c(8)))
    e.outside("free", VOID, [PTR], spare)
    e.ret()
    return fn


def _made_comparer(rt: Runtime, item, field: int | None, largest_first: bool, on_bits: bool = False) -> ir.Function:
    """A function that puts two 8-byte items in order (by a record field if given): negative, 0 or positive.
    It is given where the two items are (as qsort wants), or (on_bits) the two items themselves."""
    cache = rt.__dict__.setdefault("made_for_kinds", {})
    key = ("compare", repr(item), field, largest_first, on_bits)
    if key in cache:
        return cache[key]
    fn = ir.Function(rt.module, ir.FunctionType(I32, [I64, I64] if on_bits else [PTR, PTR]),
                     name=rt.module.get_unique_name("compare"))
    fn.linkage = "internal"
    cache[key] = fn
    b = ir.IRBuilder(fn.append_basic_block())
    by = item.fields[field][1] if field is not None else item
    sides = []
    for pointer in fn.args:
        bits = pointer if on_bits else b.load(pointer, typ=I64)
        if field is not None:
            bits = b.load(_record_slot(b, b.inttoptr(bits, PTR), field), typ=I64)
        sides.append(_decode(b, bits, by))
    first, second = sides
    if by is Kind.HUGE:
        order = b.trunc(b.call(rt.helper("alk_huge_compare"), [first, second]), I32)
    elif by is Kind.DECIMAL and _MODE["exact"]:
        order = b.trunc(b.call(rt.helper("alk_exact_compare"), [first, second]), I32)
    elif by is Kind.TEXT or isinstance(by, ChoiceKind):
        # Alphabetical whatever the capitals (asha before Dev); capitals only decide between equal words.
        ignoring_case = b.call(rt.outside_function("_stricmp", I32, [PTR, PTR]), [first, second])
        exactly = b.call(rt.outside_function("strcmp", I32, [PTR, PTR]), [first, second])
        order = b.select(b.icmp_signed("==", ignoring_case, ir.Constant(I32, 0)), exactly, ignoring_case)
    else:
        less = b.fcmp_ordered("<", first, second) if by is Kind.DECIMAL else b.icmp_signed("<", first, second)
        more = b.fcmp_ordered(">", first, second) if by is Kind.DECIMAL else b.icmp_signed(">", first, second)
        order = b.sub(b.zext(more, I32), b.zext(less, I32))
    b.ret(b.neg(order) if largest_first else order)
    return fn


def _made_first_in_order(rt: Runtime, item, field: int | None, largest_first: bool) -> ir.Function:
    """A function giving where (counting from 0) the item that would come first when sorted is: the earliest
    such item if several are equal. The list must not be empty."""
    cache = rt.__dict__.setdefault("made_for_kinds", {})
    key = ("first in order", repr(item), field, largest_first)
    if key in cache:
        return cache[key]
    compare = _made_comparer(rt, item, field, largest_first)
    fn = ir.Function(rt.module, ir.FunctionType(I64, [PTR]), name=rt.module.get_unique_name("first_in_order"))
    fn.linkage = "internal"
    cache[key] = fn
    entry, loop, check, done = (fn.append_basic_block(n) for n in ("entry", "loop", "check", "done"))
    b = ir.IRBuilder(entry)
    length = b.load(_field(b, fn.args[0], LENGTH), typ=I64)
    memory = b.load(_field(b, fn.args[0], 2), typ=PTR)
    b.branch(loop)
    b.position_at_end(loop)
    at, best = b.phi(I64), b.phi(I64)
    at.add_incoming(ir.Constant(I64, 1), entry)
    best.add_incoming(ir.Constant(I64, 0), entry)
    b.cbranch(b.icmp_signed("<", at, length), check, done)
    b.position_at_end(check)
    order = b.call(compare, [b.gep(memory, [at], source_etype=I64), b.gep(memory, [best], source_etype=I64)])
    at.add_incoming(b.add(at, ir.Constant(I64, 1)), check)
    best.add_incoming(b.select(b.icmp_signed("<", order, ir.Constant(I32, 0)), at, best), check)
    b.branch(loop)
    b.position_at_end(done)
    b.ret(best)
    return fn


def copy_value(rt: Runtime, b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    """A deep copy of a list or record: nothing inside it is shared with the original."""
    if not _is_container(kind):
        return value
    return b.call(_made_once(rt, "copy", kind, lambda fn: _make_copy(rt, fn, kind)), [value])


def _make_copy(rt: Runtime, fn: ir.Function, kind) -> None:
    if isinstance(kind, TableKind):
        b = ir.IRBuilder(fn.append_basic_block())
        copy = b.call(rt.outside_function("malloc", PTR, [I64]), [ir.Constant(I64, 16)])
        for which, part_kind in ((0, kind.keys), (1, kind.values)):
            part = copy_value(rt, b, _table_part(b, fn.args[0], which), part_kind)
            b.store(part, b.gep(copy, [ir.Constant(I64, which)], source_etype=PTR))
        b.ret(copy)
        return
    if isinstance(kind, VariantKind):
        _by_kind(rt, fn, kind, lambda b, v, option: copy_value(rt, b, v, option))
        return
    if isinstance(kind, MaybeKind):
        _maybe(rt, fn, kind, lambda b: ir.Constant(PTR, None),
               lambda b, v: _wrap(rt, b, copy_value(rt, b, v, kind.inner), kind.inner))
        return
    if isinstance(kind, RecordKind):
        b = ir.IRBuilder(fn.append_basic_block())
        copy = _new_record(rt, b, kind)
        for index, (_, field_kind) in enumerate(kind.fields):
            bits = b.load(_record_slot(b, fn.args[0], index), typ=I64)
            if _is_container(field_kind):
                bits = b.ptrtoint(copy_value(rt, b, b.inttoptr(bits, PTR), field_kind), I64)
            b.store(bits, _record_slot(b, copy, index))
        b.ret(copy)
        return
    item = kind.item
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    if not _is_container(item):  # numbers, text, ...: copying the 8-byte items is a full copy
        b.ret(b.call(rt.helper("alk_list_copy"), [fn.args[0]]))
        return
    length = b.load(_field(b, fn.args[0], LENGTH), typ=I64)
    copy = b.call(rt.helper("alk_list_new"), [length])

    def step(b, bits, at):
        inner = copy_value(rt, b, b.inttoptr(bits, PTR), item)
        b.call(rt.helper("alk_list_push"), [copy, b.ptrtoint(inner, I64)])

    _each_item(rt, fn, fn.args[0], step, lambda b, length: b.ret(copy))
    b.branch(fn.blocks[1])


def _kept_apart(kind) -> bool:
    """Is a value of this kind held in memory of its own (so keeping it means copying that memory)?"""
    return _is_container(kind) or kind in (Kind.TEXT, Kind.HUGE, Kind.COMPLEX)


def keep_value(rt: Runtime, b: ir.IRBuilder, value: ir.Value, kind) -> ir.Value:
    """A deep copy of a value, text and all, made in the memory in use: for what outlives a website's request
    (alankar/runtime/webserver.py). Nothing stays nothing."""
    if not _kept_apart(kind):
        return value
    return b.call(_made_once(rt, "keep", kind, lambda fn: _make_keep(rt, fn, kind)), [value])


def _make_keep(rt: Runtime, fn: ir.Function, kind) -> None:
    if isinstance(kind, VariantKind):
        _by_kind(rt, fn, kind, lambda b, v, option: keep_value(rt, b, v, option))
        return
    if isinstance(kind, MaybeKind):
        _maybe(rt, fn, kind, lambda b: ir.Constant(PTR, None),
               lambda b, v: _wrap(rt, b, keep_value(rt, b, v, kind.inner), kind.inner))
        return
    entry, nothing, something = (fn.append_basic_block(n) for n in ("entry", "nothing", "something"))
    b = ir.IRBuilder(entry)
    b.cbranch(b.icmp_unsigned("==", fn.args[0], ir.Constant(PTR, None)), nothing, something)
    b.position_at_end(nothing)
    b.ret(ir.Constant(PTR, None))
    b.position_at_end(something)
    given = fn.args[0]
    if kind is Kind.TEXT:
        b.ret(b.call(rt.helper("alk_strdup"), [given]))
        return
    if kind in (Kind.HUGE, Kind.COMPLEX):  # one piece of memory: its size is in the 16 bytes before it
        size = b.and_(b.load(b.gep(given, [ir.Constant(I64, -16)], source_etype=I8), typ=I64),
                      ir.Constant(I64, ~(1 << 62)))
        copy = b.call(rt.outside_function("malloc", PTR, [I64]), [size])
        b.call(rt.outside_function("memcpy", PTR, [PTR, PTR, I64]), [copy, given, size])
        b.ret(copy)
        return
    if isinstance(kind, TableKind):
        copy = b.call(rt.outside_function("malloc", PTR, [I64]), [ir.Constant(I64, 16)])
        for which, part_kind in ((0, kind.keys), (1, kind.values)):
            part = keep_value(rt, b, _table_part(b, given, which), part_kind)
            b.store(part, b.gep(copy, [ir.Constant(I64, which)], source_etype=PTR))
        b.ret(copy)
        return
    if isinstance(kind, RecordKind):
        copy = _new_record(rt, b, kind)
        for index, (_, field_kind) in enumerate(kind.fields):
            bits = b.load(_record_slot(b, given, index), typ=I64)
            if _kept_apart(field_kind):
                bits = b.ptrtoint(keep_value(rt, b, b.inttoptr(bits, PTR), field_kind), I64)
            b.store(bits, _record_slot(b, copy, index))
        b.ret(copy)
        return
    item = kind.item
    if not _kept_apart(item):  # numbers, yes or no, ...: copying the 8-byte items is a full copy
        b.ret(b.call(rt.helper("alk_list_copy"), [given]))
        return
    length = b.load(_field(b, given, LENGTH), typ=I64)
    copy = b.call(rt.helper("alk_list_new"), [length])
    loop = ir.Function(rt.module, ir.FunctionType(PTR, [PTR, PTR]), name=rt.module.get_unique_name("keep.items"))
    loop.linkage = "internal"

    def step(lb, bits, at):
        inner = keep_value(rt, lb, lb.inttoptr(bits, PTR), item)
        lb.call(rt.helper("alk_list_push"), [loop.args[1], lb.ptrtoint(inner, I64)])

    _each_item(rt, loop, loop.args[0], step, lambda lb, length: lb.ret(loop.args[1]))
    b.ret(b.call(loop, [given, copy]))


def build_module(program: InstructionList, triple: str | None = None) -> ir.Module:
    """Write the program as LLVM IR: a `main` function that runs each instruction in order."""
    _MODE["exact"] = program.exact
    try:
        return _build_module(program, triple)
    finally:
        _MODE["exact"] = False


def _this_system_triple() -> str:
    """This computer's: on Windows, MinGW-w64's (linked by Zig), or Microsoft's with ALANKAR_TOOLCHAIN=msvc."""
    if sys.platform == "win32":
        from .zig_windows import program_triple
        return program_triple()
    return llvm.get_process_triple()


def _build_module(program: InstructionList, triple: str | None = None) -> ir.Module:
    module = ir.Module(name="alankar_program")
    module.triple = triple or _this_system_triple()
    rt = Runtime(module)
    rt.recording = program.recording  # stopping with a message also records it
    rt.exact = program.exact
    rt.strict = program.strict
    rt.windowed = program.windowed  # stopping with a message also shows it in a box
    rt.debugging = program.debugging
    rt.target = program.target
    rt.serves = program.serves  # (a website: requests have memory of their own, and a mistake answers one)

    # Every taught sentence first, so main and the sentences themselves can use any of them.
    functions: dict[str, ir.Function] = {}
    for f in program.functions:
        returns = machine_type(f.result_kind) if f.result_kind is not None else VOID
        params = [PTR if name in f.places else machine_type(kind) for name, kind in f.params]
        made = ir.Function(module, ir.FunctionType(returns, params),
                           name=module.get_unique_name("taught." + re.sub(r"[^A-Za-z0-9_.]", "_", f.name)))
        made.linkage = "internal"
        functions[f.name] = made

    # (the WASI C library calls a main that is given nothing __main_void; on Linux, windows_api.c's main runs the
    # program on a thread with as much stack as Windows gives it)
    main = ("__main_void" if module.triple.startswith("wasm") else "alk_program_main" if program.target == "linux"
            else "main")
    m = _FunctionBuilder(rt, ir.Function(module, ir.FunctionType(I32, []), name=main), functions, program.shared)
    if program.target == "windows" and _needs_utf8_console(program):
        m.call("alk_use_utf8_console")
    if program.target in ("windows", "linux") and program.functions:  # (only a taught sentence can use itself)
        m.call("alk_guard_stack")
    for instruction in program.instructions:
        m.step(instruction)
    # exit code 0 means "finished without problems" ('alankar test': 1 if a test failed)
    m.b.ret(getattr(m, "exit_code", ir.Constant(I32, 0)))

    for f in program.functions:
        body = _FunctionBuilder(rt, functions[f.name], functions, f.handler)
        for argument, (name, kind) in zip(functions[f.name].args, f.params):
            if name in f.places:  # the input is kept where the name it was given is kept: changes go there
                body.slots[name], body.kinds[name] = argument, kind
            else:
                body.b.store(argument, body.slot(name, kind))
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
    outside = {"typed_words", "setting", "run_program", "get_page", "folder_files", "read_file", "ask_ai", "next_key"}  # text from outside
    return any(isinstance(i, AskFor) or (isinstance(i, ins.TextTool) and i.tool in outside) for i in every) or any(
        c.kind is Kind.TEXT and not str(c.value).isascii() for c in program.constants())


# The processor a program is built for, and what its code is tuned for, as clang sets them by default: any
# x86-64 processor, tuned for today's typical ones ("generic"). The tuning is what makes LLVM divide with a fast
# 32-bit instruction whenever both numbers fit in 32 bits, among other choices.
CPU_SETTINGS = {"x86_64": ("x86-64", "generic")}


def this_computer() -> tuple[str, str, str]:
    """The processor of the computer the compiler runs on, its features, and clang's tuning: for a program built
    for this computer only ('--for-this-computer'), which may use instructions older processors don't have."""
    llvm.initialize_native_target()
    return llvm.get_host_cpu_name(), llvm.get_host_cpu_features().flatten(), "generic"


def _with_cpu_settings(text: str, cpu: tuple) -> str:
    """The module's IR with every function marked with the processor and tuning (as clang marks them)."""
    import re
    group = "#4242"
    marked = re.sub(r"^(define [^\n]*?)\s*$", lambda m: f"{m.group(1)} {group}", text, flags=re.MULTILINE)
    features = f' "target-features"="{cpu[1]}"' if len(cpu) > 2 and cpu[1] else ""
    tune = cpu[-1]
    return marked + f'\nattributes {group} = {{ "target-cpu"="{cpu[0]}"{features} "tune-cpu"="{tune}" }}\n'


def compile_to_object(module: ir.Module, optimise: int = 2, for_this_computer: bool = False) -> tuple[bytes, str]:
    """Hand the IR to LLVM. Returns (object file bytes, the optimised IR as text).
    for_this_computer: use every instruction this computer's processor has (the program may not run on others)."""
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    llvm.initialize_native_asmparser()  # for machine instructions written in the program
    if not module.triple.startswith("x86_64"):  # WebAssembly, ...
        llvm.initialize_all_targets()
        llvm.initialize_all_asmprinters()

    cpu = CPU_SETTINGS.get(module.triple.split("-")[0])
    if cpu and for_this_computer:
        cpu = this_computer()
    compiled = llvm.parse_assembly(_with_cpu_settings(str(module), cpu) if cpu else str(module))
    compiled.verify()

    target = llvm.Target.from_triple(compiled.triple)
    machine = target.create_target_machine(cpu=cpu[0] if cpu else "", features=cpu[1] if cpu and len(cpu) > 2 else "",
                                           opt=optimise, reloc="default", codemodel="default")
    compiled.data_layout = str(machine.target_data)

    if optimise:
        tuning = llvm.create_pipeline_tuning_options(speed_level=optimise)
        passes = llvm.create_pass_builder(machine, tuning)
        passes.getModulePassManager().run(compiled, passes)

    return machine.emit_object(compiled), str(compiled)

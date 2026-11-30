"""Runtime: the small built-in helpers that ship inside every Alankar program.

Each helper is written directly as LLVM IR and added to a program's module
the first time the program needs it, so a program carries only the helpers
it actually uses. Helpers are 'internal', which lets LLVM inline them away
entirely when that is faster.

Helpers lean on the C runtime that comes with Windows (puts, printf, fgets,
strtod, malloc) for input, output and memory; a later version can replace those with direct system calls
for the smallest boards.
"""

from __future__ import annotations

from typing import Callable

from llvmlite import ir

VOID = ir.VoidType()
I32 = ir.IntType(32)
I64 = ir.IntType(64)
F64 = ir.DoubleType()
PTR = ir.PointerType()  # LLVM's opaque pointer; text is a pointer to UTF-8 bytes ending in 0

UTF8_CODE_PAGE = 65001

HelperBody = Callable[["Runtime", ir.Function], None]
_HELPERS: dict[str, tuple[ir.FunctionType, HelperBody]] = {}


def _helper(name: str, returns: ir.Type, *params: ir.Type):
    def register(body: HelperBody) -> HelperBody:
        _HELPERS[name] = (ir.FunctionType(returns, params), body)
        return body
    return register


class Runtime:
    """Adds helpers, outside functions and constant text to one module, on demand."""

    def __init__(self, module: ir.Module):
        self.module = module
        self._texts: dict[str, ir.GlobalVariable] = {}

    def helper(self, name: str) -> ir.Function:
        if name in self.module.globals:
            return self.module.globals[name]
        signature, body = _HELPERS[name]
        fn = ir.Function(self.module, signature, name)
        fn.linkage = "internal"
        body(self, fn)
        return fn

    def outside_function(self, name: str, returns: ir.Type, params: list[ir.Type], var_arg=False) -> ir.Function:
        """Declare a function provided by the operating system or C runtime."""
        if name in self.module.globals:
            return self.module.globals[name]
        return ir.Function(self.module, ir.FunctionType(returns, params, var_arg=var_arg), name)

    def global_value(self, name: str, kind: ir.Type) -> ir.GlobalVariable:
        """A value the whole program shares, starting at zero."""
        if name in self.module.globals:
            return self.module.globals[name]
        gv = ir.GlobalVariable(self.module, kind, name=name)
        gv.linkage = "internal"
        gv.initializer = ir.Constant(kind, None)
        return gv

    def text(self, value: str) -> ir.GlobalVariable:
        """A constant piece of text in the program, stored once however often it is used."""
        if value not in self._texts:
            data = bytearray(value.encode("utf-8") + b"\0")
            kind = ir.ArrayType(ir.IntType(8), len(data))
            gv = ir.GlobalVariable(self.module, kind, name=self.module.get_unique_name("text"))
            gv.global_constant = True
            gv.linkage = "private"
            gv.unnamed_addr = True
            gv.initializer = ir.Constant(kind, data)
            gv.type = PTR  # seen from outside, every text is just a pointer, whatever its length
            self._texts[value] = gv
        return self._texts[value]


# --- Show ---------------------------------------------------------------------

@_helper("alk_show_text", VOID, PTR)
def _show_text(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    puts = rt.outside_function("puts", I32, [PTR])  # writes the text and a new line
    b.call(puts, [fn.args[0]])
    b.ret_void()


@_helper("alk_show_whole", VOID, I64)
def _show_whole(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    b.call(printf, [rt.text("%lld\n"), fn.args[0]])
    b.ret_void()


@_helper("alk_show_decimal", VOID, F64)
def _show_decimal(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    # Up to 15 significant digits: 0.1 plus 0.2 shows as 0.3, the way a person expects.
    b.call(printf, [rt.text("%.15g\n"), fn.args[0]])
    b.ret_void()


@_helper("alk_show_yes_no", VOID, ir.IntType(1))
def _show_yes_no(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    puts = rt.outside_function("puts", I32, [PTR])
    b.call(puts, [b.select(fn.args[0], rt.text("yes"), rt.text("no"))])
    b.ret_void()


# --- Console set-up -----------------------------------------------------------

@_helper("alk_use_utf8_console", VOID)
def _use_utf8_console(rt: Runtime, fn: ir.Function) -> None:
    """Tell the Windows console to show and read text as UTF-8, so text in any
    language (नमस्ते, こんにちは) works. Only added if a program has such text or asks questions."""
    b = ir.IRBuilder(fn.append_basic_block())
    for name in ("SetConsoleOutputCP", "SetConsoleCP"):
        b.call(rt.outside_function(name, I32, [I32]), [ir.Constant(I32, UTF8_CODE_PAGE)])
    b.ret_void()


# --- Small pieces of the C runtime ----------------------------------------------

I8 = ir.IntType(8)
NULL = ir.Constant(PTR, None)
STDIN, STDERR = 0, 2


def _stream(rt: Runtime, b: ir.IRBuilder, number: int) -> ir.Value:
    """stdin or stderr: the Universal C runtime hands them out through __acrt_iob_func."""
    iob = rt.outside_function("__acrt_iob_func", PTR, [I32])
    return b.call(iob, [ir.Constant(I32, number)])


def _flush_all(rt: Runtime, b: ir.IRBuilder) -> None:
    b.call(rt.outside_function("fflush", I32, [PTR]), [NULL])


def _malloc(rt: Runtime, b: ir.IRBuilder, size: ir.Value) -> ir.Value:
    # Phase 1 programs are short and run once, so memory for text is never given back.
    return b.call(rt.outside_function("malloc", PTR, [I64]), [size])


# --- Stopping ---------------------------------------------------------------------

@_helper("alk_stop", VOID, PTR)
def _stop(rt: Runtime, fn: ir.Function) -> None:
    """Stop the program with a message for the person, and exit code 1."""
    fn.attributes.add("noreturn")
    b = ir.IRBuilder(fn.append_basic_block())
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    b.call(fprintf, [_stream(rt, b, STDERR), rt.text("%s\n"), fn.args[0]])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()


def _stop_with_value(rt: Runtime, fn: ir.Function) -> None:
    """Like alk_stop, but the message is a printf form filled in with one decimal number."""
    fn.attributes.add("noreturn")
    b = ir.IRBuilder(fn.append_basic_block())
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    stderr = _stream(rt, b, STDERR)
    b.call(fprintf, [stderr, fn.args[0], fn.args[1]])
    b.call(fprintf, [stderr, rt.text("\n")])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()


_helper("alk_stop_with", VOID, PTR, F64)(_stop_with_value)


# --- Lists -------------------------------------------------------------------------
# A list is {length, capacity, items}: items is room for `capacity` 8-byte values.

LIST = ir.LiteralStructType([I64, I64, PTR])
LENGTH, CAPACITY, ITEMS = 0, 1, 2


def _field(b: ir.IRBuilder, items: ir.Value, which: int) -> ir.Value:
    return b.gep(items, [ir.Constant(I32, 0), ir.Constant(I32, which)], source_etype=LIST)


def _slot(b: ir.IRBuilder, memory: ir.Value, index: ir.Value) -> ir.Value:
    return b.gep(memory, [index], source_etype=I64)


@_helper("alk_list_new", PTR, I64)
def _list_new(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    wanted = fn.args[0]
    capacity = b.select(b.icmp_signed("<", wanted, ir.Constant(I64, 4)), ir.Constant(I64, 4), wanted)
    made = _malloc(rt, b, ir.Constant(I64, 24))
    b.store(ir.Constant(I64, 0), _field(b, made, LENGTH))
    b.store(capacity, _field(b, made, CAPACITY))
    b.store(_malloc(rt, b, b.mul(capacity, ir.Constant(I64, 8))), _field(b, made, ITEMS))
    b.ret(made)


@_helper("alk_list_push", VOID, PTR, I64)
def _list_push(rt: Runtime, fn: ir.Function) -> None:
    entry, grow, put = (fn.append_basic_block(n) for n in ("entry", "grow", "put"))
    items, value = fn.args
    b = ir.IRBuilder(entry)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    capacity = b.load(_field(b, items, CAPACITY), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.cbranch(b.icmp_signed("==", length, capacity), grow, put)

    b.position_at_end(grow)  # full: double the room
    bigger = b.mul(capacity, ir.Constant(I64, 2))
    realloc = rt.outside_function("realloc", PTR, [PTR, I64])
    moved = b.call(realloc, [memory, b.mul(bigger, ir.Constant(I64, 8))])
    b.store(bigger, _field(b, items, CAPACITY))
    b.store(moved, _field(b, items, ITEMS))
    b.branch(put)

    b.position_at_end(put)
    room = b.phi(PTR)
    room.add_incoming(memory, entry)
    room.add_incoming(moved, grow)
    b.store(value, _slot(b, room, length))
    b.store(b.add(length, ir.Constant(I64, 1)), _field(b, items, LENGTH))
    b.ret_void()


@_helper("alk_list_length", I64, PTR)
def _list_length(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(_field(b, fn.args[0], LENGTH), typ=I64))


@_helper("alk_list_get", I64, PTR, I64, PTR)
def _list_get(rt: Runtime, fn: ir.Function) -> None:
    """The item at a position counting from 1; outside the list, stop with the message."""
    entry, missing, found = (fn.append_basic_block(n) for n in ("entry", "missing", "found"))
    items, position, message = fn.args
    b = ir.IRBuilder(entry)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    inside = b.and_(b.icmp_signed(">=", position, ir.Constant(I64, 1)), b.icmp_signed("<=", position, length))
    b.cbranch(inside, found, missing)

    b.position_at_end(missing)
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    stderr = _stream(rt, b, STDERR)
    b.call(fprintf, [stderr, message, position, length])
    b.call(fprintf, [stderr, rt.text("\n")])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()

    b.position_at_end(found)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.ret(b.load(_slot(b, memory, b.sub(position, ir.Constant(I64, 1))), typ=I64))


@_helper("alk_list_copy", PTR, PTR)
def _list_copy(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    original = fn.args[0]
    length = b.load(_field(b, original, LENGTH), typ=I64)
    copy = b.call(rt.helper("alk_list_new"), [length])
    memcpy = rt.outside_function("memcpy", PTR, [PTR, PTR, I64])
    b.call(memcpy, [b.load(_field(b, copy, ITEMS), typ=PTR), b.load(_field(b, original, ITEMS), typ=PTR),
                    b.mul(length, ir.Constant(I64, 8))])
    b.store(length, _field(b, copy, LENGTH))
    b.ret(copy)


def _each_item(rt: Runtime, fn: ir.Function, items: ir.Value, step, finish) -> None:
    """Emit: for every item, call step(builder, item bits, position from 0); then finish(builder)."""
    entry, loop, body, done = (fn.append_basic_block(n) for n in ("entry", "loop", "body", "done"))
    b = ir.IRBuilder(entry)
    counter = b.alloca(I64)
    b.store(ir.Constant(I64, 0), counter)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.branch(loop)
    b.position_at_end(loop)
    at = b.load(counter, typ=I64)
    b.cbranch(b.icmp_signed("<", at, length), body, done)
    b.position_at_end(body)
    step(b, b.load(_slot(b, memory, at), typ=I64), at)
    b.store(b.add(at, ir.Constant(I64, 1)), counter)
    b.branch(loop)
    b.position_at_end(done)
    finish(b, length)


@_helper("alk_list_to_decimal", PTR, PTR)
def _list_to_decimal(rt: Runtime, fn: ir.Function) -> None:
    made = []

    def step(b, bits, at):
        b.call(rt.helper("alk_list_push"), [made[0], b.bitcast(b.sitofp(bits, F64), I64)])

    def finish(b, length):
        b.ret(made[0])

    # make the new list first, in a block of its own before the loop
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    length = b.load(_field(b, fn.args[0], LENGTH), typ=I64)
    made.append(b.call(rt.helper("alk_list_new"), [length]))
    _each_item(rt, fn, fn.args[0], step, finish)
    b.branch(fn.blocks[1])


def _list_to_text(item: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        """'1, 2, 3', or 'an empty list'."""
        start = fn.append_basic_block("start")
        b = ir.IRBuilder(start)
        written = b.alloca(PTR)
        b.store(rt.text(""), written)
        join = rt.helper("alk_join")

        def step(b, bits, at):
            match item:
                case "whole":
                    text = b.call(rt.helper("alk_whole_to_text"), [bits])
                case "decimal":
                    text = b.call(rt.helper("alk_decimal_to_text"), [b.bitcast(bits, F64)])
                case "text":
                    text = b.inttoptr(bits, PTR)
                case _:
                    text = b.select(b.trunc(bits, ir.IntType(1)), rt.text("yes"), rt.text("no"))
            so_far = b.load(written, typ=PTR)
            so_far = b.select(b.icmp_signed("==", at, ir.Constant(I64, 0)), so_far, b.call(join, [so_far, rt.text(", ")]))
            b.store(b.call(join, [so_far, text]), written)

        def finish(b, length):
            b.ret(b.select(b.icmp_signed("==", length, ir.Constant(I64, 0)), rt.text("an empty list"),
                           b.load(written, typ=PTR)))

        _each_item(rt, fn, fn.args[0], step, finish)
        b.branch(fn.blocks[1])
    return body


for _item in ("whole", "decimal", "text", "yes_no"):
    _helper(f"alk_list_to_text_{_item}", PTR, PTR)(_list_to_text(_item))


@_helper("alk_text_length", I64, PTR)
def _text_length(rt: Runtime, fn: ir.Function) -> None:
    """How many letters: every byte except the follow-on bytes of a UTF-8 letter (10xxxxxx)."""
    entry, loop, count, done = (fn.append_basic_block(n) for n in ("entry", "loop", "count", "done"))
    b = ir.IRBuilder(entry)
    at, letters = b.alloca(I64), b.alloca(I64)
    b.store(ir.Constant(I64, 0), at)
    b.store(ir.Constant(I64, 0), letters)
    b.branch(loop)
    b.position_at_end(loop)
    here = b.load(at, typ=I64)
    byte = b.load(b.gep(fn.args[0], [here], source_etype=I8), typ=I8)
    b.cbranch(b.icmp_unsigned("==", byte, ir.Constant(I8, 0)), done, count)
    b.position_at_end(count)
    starts_letter = b.icmp_unsigned("!=", b.and_(byte, ir.Constant(I8, 0xC0)), ir.Constant(I8, 0x80))
    b.store(b.add(b.load(letters, typ=I64), b.zext(starts_letter, I64)), letters)
    b.store(b.add(here, ir.Constant(I64, 1)), at)
    b.branch(loop)
    b.position_at_end(done)
    b.ret(b.load(letters, typ=I64))


# --- Maths -----------------------------------------------------------------------

def _times_checked(rt: Runtime, b: ir.IRBuilder, a: ir.Value, c: ir.Value) -> tuple[ir.Value, ir.Value]:
    """a times c, and whether the answer was too big for a whole number."""
    pair = ir.LiteralStructType([I64, ir.IntType(1)])
    multiply = rt.outside_function("llvm.smul.with.overflow.i64", pair, [I64, I64])
    both = b.call(multiply, [a, c])
    return b.extract_value(both, 0), b.extract_value(both, 1)


@_helper("alk_power_whole", I64, I64, I64, PTR)
def _power_whole(rt: Runtime, fn: ir.Function) -> None:
    """base to the power of exponent (0 or more), by repeated squaring: 2^10 takes 4 steps, not 10.
    If the answer is too big for a whole number, stop with the message instead of giving a wrong one."""
    entry, loop, odd, next_step, done, too_big = (fn.append_basic_block(n) for n in
                                                  ("entry", "loop", "odd", "next", "done", "too_big"))
    base, exponent, message = fn.args
    b = ir.IRBuilder(entry)
    b.branch(loop)

    b.position_at_end(loop)
    result = b.phi(I64)
    square = b.phi(I64)
    left = b.phi(I64)
    result.add_incoming(ir.Constant(I64, 1), entry)
    square.add_incoming(base, entry)
    left.add_incoming(exponent, entry)
    b.cbranch(b.icmp_signed("==", left, ir.Constant(I64, 0)), done, odd)

    b.position_at_end(odd)  # if the lowest bit is set, multiply this square in
    is_odd = b.icmp_signed("!=", b.and_(left, ir.Constant(I64, 1)), ir.Constant(I64, 0))
    multiplied, multiply_too_big = _times_checked(rt, b, result, square)
    with_square = b.select(is_odd, multiplied, result)
    rest = b.ashr(left, ir.Constant(I64, 1))
    squared, square_too_big = _times_checked(rt, b, square, square)
    # The next square only matters if there are bits left to use it.
    overflow = b.or_(b.and_(is_odd, multiply_too_big),
                     b.and_(b.icmp_signed("!=", rest, ir.Constant(I64, 0)), square_too_big))
    b.cbranch(overflow, too_big, next_step)

    b.position_at_end(next_step)
    result.add_incoming(with_square, next_step)
    square.add_incoming(squared, next_step)
    left.add_incoming(rest, next_step)
    b.branch(loop)

    b.position_at_end(done)
    b.ret(result)

    b.position_at_end(too_big)
    b.call(rt.helper("alk_stop"), [message])
    b.unreachable()


# --- Failures --------------------------------------------------------------------

def _failure(rt: Runtime) -> tuple[ir.GlobalVariable, ir.GlobalVariable]:
    return rt.global_value("alk.failed", ir.IntType(1)), rt.global_value("alk.failure", PTR)


@_helper("alk_fail", VOID, PTR)
def _fail(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    failed, failure = _failure(rt)
    b.store(ir.Constant(ir.IntType(1), 1), failed)
    b.store(fn.args[0], failure)
    b.ret_void()


@_helper("alk_failed", ir.IntType(1))
def _failed(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(_failure(rt)[0], typ=ir.IntType(1)))


@_helper("alk_clear_failure", VOID)
def _clear_failure(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.store(ir.Constant(ir.IntType(1), 0), _failure(rt)[0])
    b.ret_void()


@_helper("alk_stop_if_failed", VOID, PTR)
def _stop_if_failed(rt: Runtime, fn: ir.Function) -> None:
    """A failure nothing handled: stop, saying where (fn.args[0]) and what the failure said."""
    entry, stop, fine = (fn.append_basic_block(n) for n in ("entry", "stop", "fine"))
    b = ir.IRBuilder(entry)
    failed, failure = _failure(rt)
    b.cbranch(b.load(failed, typ=ir.IntType(1)), stop, fine)
    b.position_at_end(stop)
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    b.call(fprintf, [_stream(rt, b, STDERR), rt.text("%s%s\n"), fn.args[0], b.load(failure, typ=PTR)])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()
    b.position_at_end(fine)
    b.ret_void()


# --- Ask ------------------------------------------------------------------------

LINE_SIZE = 4096  # the longest answer that can be typed, in bytes


@_helper("alk_read_line", PTR, PTR)
def _read_line(rt: Runtime, fn: ir.Function) -> None:
    """Show the prompt, then read one line typed by the person (without its line ending)."""
    start, missing, done = (fn.append_basic_block(n) for n in ("start", "missing", "done"))
    b = ir.IRBuilder(start)
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    b.call(printf, [rt.text("%s"), fn.args[0]])
    _flush_all(rt, b)
    buffer = _malloc(rt, b, ir.Constant(I64, LINE_SIZE))
    fgets = rt.outside_function("fgets", PTR, [PTR, I32, PTR])
    got = b.call(fgets, [buffer, ir.Constant(I32, LINE_SIZE), _stream(rt, b, STDIN)])
    b.cbranch(b.icmp_unsigned("==", got, NULL), missing, done)

    b.position_at_end(missing)
    b.call(rt.helper("alk_stop"), [rt.text(
        "\nThe program asked a question, but there was no answer to read. "
        "Run it in a terminal so you can type the answer.")])
    b.unreachable()

    b.position_at_end(done)
    strcspn = rt.outside_function("strcspn", I64, [PTR, PTR])
    length = b.call(strcspn, [buffer, rt.text("\r\n")])
    b.store(ir.Constant(I8, 0), b.gep(buffer, [length], source_etype=I8))
    b.ret(buffer)


@_helper("alk_read_number", F64, PTR)
def _read_number(rt: Runtime, fn: ir.Function) -> None:
    """Ask until the person types a number; spaces around it are fine."""
    entry, ask, skip, check_space, after, good, bad = (fn.append_basic_block(n) for n in
        ("entry", "ask", "skip", "check_space", "after", "good", "bad"))
    b = ir.IRBuilder(entry)
    end_slot = b.alloca(PTR, name="end")
    b.branch(ask)

    b.position_at_end(ask)
    text = b.call(rt.helper("alk_read_line"), [fn.args[0]])
    strtod = rt.outside_function("strtod", F64, [PTR, PTR])
    number = b.call(strtod, [text, end_slot])
    end = b.load(end_slot, typ=PTR)
    b.cbranch(b.icmp_unsigned("==", end, text), bad, skip)  # nothing was a number

    b.position_at_end(skip)  # step over spaces after the number
    here = b.phi(PTR)
    here.add_incoming(end, ask)
    char = b.load(here, typ=I8)
    is_space = b.or_(b.icmp_unsigned("==", char, ir.Constant(I8, ord(" "))),
                     b.icmp_unsigned("==", char, ir.Constant(I8, ord("\t"))))
    b.cbranch(is_space, check_space, after)

    b.position_at_end(check_space)
    here.add_incoming(b.gep(here, [ir.Constant(I64, 1)], source_etype=I8), check_space)
    b.branch(skip)

    b.position_at_end(after)  # anything left over means it wasn't only a number
    b.cbranch(b.icmp_unsigned("==", char, ir.Constant(I8, 0)), good, bad)

    b.position_at_end(good)
    b.ret(number)

    b.position_at_end(bad)
    b.call(rt.outside_function("puts", I32, [PTR]), [rt.text("Please type a number, for example 42 or 3.5.")])
    b.branch(ask)


# --- Text ---------------------------------------------------------------------------

@_helper("alk_join", PTR, PTR, PTR)
def _join(rt: Runtime, fn: ir.Function) -> None:
    """New text: the first piece followed by the second."""
    b = ir.IRBuilder(fn.append_basic_block())
    strlen = rt.outside_function("strlen", I64, [PTR])
    memcpy = rt.outside_function("memcpy", PTR, [PTR, PTR, I64])
    first, second = fn.args
    n1, n2 = b.call(strlen, [first]), b.call(strlen, [second])
    joined = _malloc(rt, b, b.add(b.add(n1, n2), ir.Constant(I64, 1)))
    b.call(memcpy, [joined, first, n1])
    b.call(memcpy, [b.gep(joined, [n1], source_etype=I8), second, b.add(n2, ir.Constant(I64, 1))])
    b.ret(joined)


def _number_to_text(form: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        text = _malloc(rt, b, ir.Constant(I64, 32))  # the longest number is 24 characters
        sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
        b.call(sprintf, [text, rt.text(form), fn.args[0]])
        b.ret(text)
    return body


# Written exactly as 'show' writes them.
_helper("alk_whole_to_text", PTR, I64)(_number_to_text("%lld"))
_helper("alk_decimal_to_text", PTR, F64)(_number_to_text("%.15g"))

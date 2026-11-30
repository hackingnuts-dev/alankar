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


# --- Maths -----------------------------------------------------------------------

@_helper("alk_power_whole", I64, I64, I64)
def _power_whole(rt: Runtime, fn: ir.Function) -> None:
    """base to the power of exponent (0 or more), by repeated squaring: 2^10 takes 4 steps, not 10."""
    entry, loop, odd, next_step, done = (fn.append_basic_block(n) for n in ("entry", "loop", "odd", "next", "done"))
    base, exponent = fn.args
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
    with_square = b.select(is_odd, b.mul(result, square), result)
    b.branch(next_step)

    b.position_at_end(next_step)
    result.add_incoming(with_square, next_step)
    square.add_incoming(b.mul(square, square), next_step)
    left.add_incoming(b.ashr(left, ir.Constant(I64, 1)), next_step)
    b.branch(loop)

    b.position_at_end(done)
    b.ret(result)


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

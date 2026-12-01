"""Runtime helpers for the debugger ('alankar debug', and Run and Debug in VS Code).

A program built for debugging calls alk_debug_line before each of its own lines. That is quick when nothing
should happen; the program pauses when the line says 'pause here', has a breakpoint, or when stepping. While
paused it reads commands, one per line, from standard input. The ALANKAR_DEBUG setting says who is typing:

    terminal   a person: plain-English prompts and answers ('show me the value of total' -> 'total is 5')
    protocol   VS Code's debug adapter (alankar/debugger): short lines, each starting with the byte 01
    (unset)    nobody: the program never pauses, so a debug build runs like any other

ALANKAR_BREAKPOINTS lists the lines to pause at ("3,7,12"); 'breakpoints 3,7' changes them while paused.

The commands (both ways of typing them work in both modes):
    go on / continue / c                        carry on until the next pause
    next / step / n / s  (or an empty line)     do this line, then pause at the next one
    show me the value of total / value total    a name's value
    show me everything / names                  every name's value
    breakpoints 3,7                             pause at these lines from now on
    stop / stop the program                     end the program here
    help                                        list the commands
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper, _stream, STDIN

OFF, TERMINAL, PROTOCOL = 1, 2, 3
MARK = "\x01"
LINES = 1 << 16  # lines a breakpoint can be on
HELP = ("  go on              carry on until the next pause\n"
        "  next               do this line, then pause again (just pressing Enter does too)\n"
        "  show me the value of total\n"
        "  show me everything\n"
        "  breakpoints 3, 7   also pause at these lines\n"
        "  stop               end the program here\n")


def _mode(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.debug_mode", I64)


def _stepping(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.debug_stepping", I64)


def _breakpoints(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.debug_breakpoints", PTR)  # one byte per line: 1 = pause there


def _shown(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.debug_shown", I64)  # how many values the last question showed


@_helper("alk_debug_set_breakpoints", VOID, PTR)
def _set_breakpoints(rt: Runtime, fn: ir.Function) -> None:
    """'3,7,12' (spaces and 'and' are fine): pause at exactly these lines from now on."""
    e = Emit(rt, fn)
    lines = e.outside("calloc", PTR, [I64, I64], e.c(LINES), e.c(1))
    e.b.store(lines, _breakpoints(rt))
    at = e.var(PTR, fn.args[0])

    def step() -> None:
        letter = e.b.load(e.get(at), typ=I8)
        is_digit = e.b.and_(e.b.icmp_unsigned(">=", letter, e.c(ord("0"), I8)),
                            e.b.icmp_unsigned("<=", letter, e.c(ord("9"), I8)))

        def number() -> None:
            end = e.var(PTR, ir.Constant(PTR, None))
            line = e.outside("strtoll", I64, [PTR, PTR, I32], e.get(at), end, e.c(10, I32))
            with e.when(e.b.and_(e.b.icmp_signed(">", line, e.c(0)), e.b.icmp_signed("<", line, e.c(LINES)))):
                e.store(e.c(1, I8), lines, line, I8)
            e.set(at, e.get(end))

        e.choose(is_digit, number, lambda: e.set(at, e.at(e.get(at), 1, I8)))

    e.loop(lambda: e.b.icmp_unsigned("!=", e.b.load(e.get(at), typ=I8), e.c(0, I8)), step)
    e.ret()


@_helper("alk_debug_start", VOID)
def _start(rt: Runtime, fn: ir.Function) -> None:
    """Read ALANKAR_DEBUG and ALANKAR_BREAKPOINTS, once."""
    e = Emit(rt, fn)
    getenv = lambda name: e.outside("getenv", PTR, [PTR], e.text(name))
    same = lambda a, b: e.b.icmp_signed("==", e.outside("strcmp", I32, [PTR, PTR], a, e.text(b)), e.c(0, I32))
    how = getenv("ALANKAR_DEBUG")
    e.b.store(e.c(OFF), _mode(rt))
    with e.when(e.b.icmp_unsigned("!=", how, ir.Constant(PTR, None))):
        with e.when(same(how, "terminal")):
            e.b.store(e.c(TERMINAL), _mode(rt))
        with e.when(same(how, "protocol")):
            e.b.store(e.c(PROTOCOL), _mode(rt))
            # what the program shows reaches VS Code straight away, not in big pieces
            stdout = e.outside("__acrt_iob_func", PTR, [I32], e.c(1, I32))
            e.outside("setvbuf", I32, [PTR, PTR, I32, I64], stdout, ir.Constant(PTR, None), e.c(4, I32), e.c(0))
    with e.when(e.b.icmp_unsigned("!=", getenv("ALANKAR_DEBUG_STEP"), ir.Constant(PTR, None))):
        e.b.store(e.c(1), _stepping(rt))  # pause at the very first line
    lines = getenv("ALANKAR_BREAKPOINTS")
    e.helper("alk_debug_set_breakpoints",
             e.b.select(e.b.icmp_unsigned("==", lines, ir.Constant(PTR, None)), e.text(""), lines))
    e.ret()


@_helper("alk_debug_value", VOID, PTR, PTR, PTR)
def _value(rt: Runtime, fn: ir.Function) -> None:
    """Show one name's value: 'total is 5', or for VS Code: 01 name, kind and value, split by tabs."""
    e = Emit(rt, fn)
    name, kind, text = fn.args
    e.b.store(e.b.add(e.b.load(_shown(rt), typ=I64), e.c(1)), _shown(rt))
    printf = lambda form, *values: e.outside("printf", I32, [PTR], e.text(form), *values, var_arg=True)
    with e.when(e.b.icmp_signed("==", e.b.load(_mode(rt), typ=I64), e.c(PROTOCOL))):
        printf(MARK + "name\t%s\t%s\t", name, kind)
        at = e.var(PTR, text)  # the value, with new lines and tabs written as \n and \t
        putchar = lambda letter: e.outside("putchar", I32, [I32], letter)

        def step() -> None:
            letter = e.b.load(e.get(at), typ=I8)
            is_line = e.b.icmp_unsigned("==", letter, e.c(10, I8))
            is_tab = e.b.icmp_unsigned("==", letter, e.c(9, I8))
            special = e.b.or_(is_line, is_tab)

            def escaped() -> None:
                putchar(e.c(ord("\\"), I32))
                putchar(e.b.select(is_line, e.c(ord("n"), I32), e.c(ord("t"), I32)))

            e.choose(special, escaped, lambda: putchar(e.b.zext(letter, I32)))
            e.set(at, e.at(e.get(at), 1, I8))

        e.loop(lambda: e.b.icmp_unsigned("!=", e.b.load(e.get(at), typ=I8), e.c(0, I8)), step)
        putchar(e.c(10, I32))
        e.ret()
    printf("%s is %s\n", name, text)
    e.ret()


def _starts(e: Emit, text: ir.Value, *words: str) -> ir.Value:
    """Does the command start with any of these (exactly, or followed by more)?"""
    found = e.c(0, BOOL)
    for word in words:
        same = e.b.icmp_signed("==", e.outside("strncmp", I32, [PTR, PTR, I64], text, e.text(word), e.c(len(word))),
                               e.c(0, I32))
        found = e.b.or_(found, same)
    return found


def _is(e: Emit, text: ir.Value, *words: str) -> ir.Value:
    found = e.c(0, BOOL)
    for word in words:
        found = e.b.or_(found, e.b.icmp_signed("==", e.outside("_stricmp", I32, [PTR, PTR], text, e.text(word)),
                                               e.c(0, I32)))
    return found


ALL = "\x02all"  # what alk_debug_read hands back for 'show me everything'


def _protocol(e: Emit) -> ir.Value:
    return e.b.icmp_signed("==", e.b.load(_mode(e.rt), typ=I64), e.c(PROTOCOL))


def _printf(e: Emit, form: str, *values) -> None:
    e.outside("printf", I32, [PTR], e.text(form), *values, var_arg=True)


def _lock(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.debug_lock", PTR)  # one thread at a time pauses


@_helper("alk_debug_line", PTR, I64, PTR, BOOL)
def _line(rt: Runtime, fn: ir.Function) -> None:
    """Before a line runs: should it pause (see the top of this file)? If not: null, straight away. If so: pause,
    and hand back the first name whose value is wanted (see alk_debug_read)."""
    e = Emit(rt, fn)
    line, text, pause = fn.args
    with e.when(e.b.icmp_signed("==", e.b.load(_mode(rt), typ=I64), e.c(0))):
        e.helper("alk_debug_start")
    mode = e.b.load(_mode(rt), typ=I64)
    with e.when(e.b.icmp_signed("==", mode, e.c(OFF))):
        e.ret(ir.Constant(PTR, None))
    known = e.b.select(e.b.icmp_unsigned("<", line, e.c(LINES)), line, e.c(0))  # (line 0 never has one)
    breakpoint_here = e.b.icmp_unsigned("!=", e.load(e.b.load(_breakpoints(rt), typ=PTR), known, I8), e.c(0, I8))
    should = e.b.or_(e.b.or_(pause, breakpoint_here), e.b.icmp_signed("!=", e.b.load(_stepping(rt), typ=I64), e.c(0)))
    with e.when(e.b.not_(should)):
        e.ret(ir.Constant(PTR, None))
    e.outside("AcquireSRWLockExclusive", VOID, [PTR], _lock(rt))
    e.outside("fflush", I32, [PTR], ir.Constant(PTR, None))
    e.choose(_protocol(e), lambda: _printf(e, MARK + "paused %lld\n", line),
             lambda: _printf(e, "\nPaused at line %lld: %s\n", line, text))
    e.ret(e.helper("alk_debug_read"))


@_helper("alk_debug_answered", PTR, PTR)
def _answered(rt: Runtime, fn: ir.Function) -> None:
    """The values asked for have been shown: finish the answer, then read the next command."""
    e = Emit(rt, fn)
    wanted = fn.args[0]
    none = e.b.icmp_signed("==", e.b.load(_shown(rt), typ=I64), e.c(0))
    one = e.b.icmp_signed("!=", e.outside("strcmp", I32, [PTR, PTR], wanted, e.text(ALL)), e.c(0, I32))
    with e.when(e.b.and_(e.b.and_(none, one), e.b.not_(_protocol(e)))):
        _printf(e, "There is no name '%s' here yet.\n", wanted)
    with e.when(e.b.and_(none, e.b.and_(e.b.not_(one), e.b.not_(_protocol(e))))):
        _printf(e, "No names have a value here yet.\n")
    with e.when(_protocol(e)):
        _printf(e, MARK + "end\n")
    e.ret(e.helper("alk_debug_read"))


@_helper("alk_debug_read", PTR)
def _read(rt: Runtime, fn: ir.Function) -> None:
    """While paused: read commands until one asks for values (hand back the name, or the 'all' marker) or says to
    go on (hand back null, and stop pausing)."""
    e = Emit(rt, fn)
    protocol = _protocol(e)
    command = e.malloc(4096)
    going = e.var(BOOL, 1)
    wanted = e.var(PTR, ir.Constant(PTR, None))

    def done(stepping: int) -> None:
        e.b.store(e.c(stepping), _stepping(rt))
        e.set(going, e.c(0, BOOL))

    def end_of_answer() -> None:
        with e.when(protocol):
            _printf(e, MARK + "end\n")

    def read_one() -> None:
        with e.when(e.b.not_(protocol)):
            _printf(e, "(debug) ")
        e.outside("fflush", I32, [PTR], ir.Constant(PTR, None))
        got = e.outside("fgets", PTR, [PTR, I32, PTR], command, e.c(4096, I32), _stream(rt, e.b, STDIN))
        with e.when(e.b.icmp_unsigned("==", got, ir.Constant(PTR, None))):  # nobody is typing any more
            done(0)
        with e.when(e.get(going)):
            asked = e.helper("alk_trim", command)
            one = _starts(e, asked, "show me the value of ", "value ")
            everything = _is(e, asked, "show me everything", "names", "everything")

            def show_one() -> None:
                e.set(wanted, e.b.select(_starts(e, asked, "value "), e.at(asked, len("value "), I8),
                                         e.at(asked, len("show me the value of "), I8)))
                e.set(going, e.c(0, BOOL))

            def show_all() -> None:
                e.set(wanted, e.text(ALL))
                e.set(going, e.c(0, BOOL))

            def other() -> None:
                with e.when(_is(e, asked, "go on", "continue", "c", "carry on")):
                    done(0)
                with e.when(e.b.and_(e.get(going), _is(e, asked, "next", "step", "n", "s", ""))):
                    done(1)
                with e.when(e.b.and_(e.get(going), _is(e, asked, "stop", "stop the program", "quit", "exit"))):
                    e.outside("fflush", I32, [PTR], ir.Constant(PTR, None))
                    e.outside("ExitProcess", VOID, [I32], e.c(0, I32))
                with e.when(e.b.and_(e.get(going), _starts(e, asked, "breakpoints"))):
                    e.helper("alk_debug_set_breakpoints", e.at(asked, len("breakpoints"), I8))
                    end_of_answer()
                with e.when(e.b.and_(e.get(going), e.b.not_(_starts(e, asked, "breakpoints")))):
                    e.choose(_is(e, asked, "help"), lambda: _printf(e, "%s", e.text(HELP)),
                             lambda: _printf(e, "I don't know that command. Type 'help' to see them.\n"))
                    end_of_answer()

            e.choose(one, show_one, lambda: e.choose(everything, show_all, other))

    e.loop(lambda: e.get(going), read_one)
    with e.when(e.b.icmp_unsigned("==", e.get(wanted), ir.Constant(PTR, None))):
        e.outside("ReleaseSRWLockExclusive", VOID, [PTR], _lock(rt))  # going on
        e.ret(ir.Constant(PTR, None))
    e.b.store(e.c(0), _shown(rt))
    e.ret(e.get(wanted))

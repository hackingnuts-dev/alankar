"""Alankar's own memory and output, instead of Microsoft's C library, for speed.

Memory. Alankar programs never give text back while they run, so memory is handed out in order from large
blocks (1 MB), one set of blocks for each thread: getting memory is a few instructions, not a call into
Windows' heap. Each piece starts with a 16-byte header holding its size, so it can still be made bigger
(in place, when it is the last piece handed out); pieces bigger than 64 KB come from the C library's own
malloc, and only those are ever given back. malloc, calloc, realloc, free and _strdup in the runtime are
these (see Runtime.outside_function).

Output. What a program shows goes into a 64 KB buffer and is written to the screen (or wherever the output
goes) with one WriteFile when the buffer is full, before the program reads what is typed, writes a message
for the person, waits, starts another program, or ends. When the output is the console itself, each line is
written at once, as people expect.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper

BLOCK = 1 << 20      # each block of memory handed out piece by piece
LARGE = 1 << 16      # pieces bigger than this come from the C library
HEADER = 16          # bytes before each piece: its size (with LARGE_FLAG for a large one)
ALIGN = 16           # every piece starts on a 16-byte boundary,
WIDE = 64            # and one of at least this many bytes on a 32-byte boundary, so vector instructions' 32-byte
                     # loads never straddle two cache lines (small text stays packed close together)
LARGE_FLAG = 1 << 62
OUT_BUFFER = 1 << 16
STD_OUTPUT_HANDLE = -11
FILE_TYPE_CHAR = 2


def _c(e: Emit, name: str, returns, params, *args):
    """A C library function itself (not Alankar's own version of it). On the web, the web's version of it."""
    if e.rt.target == "web":
        return e.b.call(e.rt.outside_function(name, returns, params), list(args))
    return e.b.call(e.rt.c_function(name, returns, params), list(args))


# --- Memory ---------------------------------------------------------------------------------

def _arena(rt: Runtime) -> tuple[ir.GlobalVariable, ir.GlobalVariable]:
    return (rt.global_value("alk.arena_next", PTR, per_thread=True),
            rt.global_value("alk.arena_end", PTR, per_thread=True))


def _header(e: Emit, piece: ir.Value) -> ir.Value:
    return e.at(piece, -HEADER, I8)


@_helper("alk_alloc", PTR, I64)
def _alloc(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    size = fn.args[0]
    serves = getattr(rt, "serves", False)  # (a website: a request's memory is its own, see webserver.py)
    with e.when(e.b.icmp_signed(">", size, e.c(LARGE))):
        base = _c(e, "malloc", PTR, [I64], e.b.add(size, e.c(HEADER)))
        e.b.store(e.b.or_(size, e.c(LARGE_FLAG)), base)
        if serves:
            from .webserver import _g
            with e.when(e.b.icmp_signed("!=", e.b.load(_g(rt, "on"), typ=I64), e.c(0))):
                e.helper("alk_scope_large", base)
        e.ret(e.at(base, HEADER, I8))
    next_, end = _arena(rt)
    need = e.b.and_(e.b.add(size, e.c(HEADER + ALIGN - 1)), e.c(-ALIGN))
    with e.when(e.b.icmp_signed(">=", size, e.c(WIDE))):  # move on so the piece itself starts at 32 bytes
        at = e.b.ptrtoint(e.b.load(next_, typ=PTR), I64)
        with e.when(e.b.icmp_unsigned("!=", at, e.c(0))):
            moved = e.b.sub(e.b.and_(e.b.add(at, e.c(HEADER + 31)), e.c(-32)), e.c(HEADER))
            e.b.store(e.b.inttoptr(moved, PTR), next_)
    here = e.b.load(next_, typ=PTR)
    room = e.b.sub(e.b.ptrtoint(e.b.load(end, typ=PTR), I64), e.b.ptrtoint(here, I64))
    with e.when(e.b.or_(e.b.icmp_unsigned("==", here, ir.Constant(PTR, None)), e.b.icmp_signed("<", room, need))):
        def new_block():
            if rt.target == "linux":  # (its pages made at once: see alk_arena_block in bridges/linux/windows_api.c)
                block = e.b.call(rt.c_function("alk_arena_block", PTR, [I64]), [e.c(BLOCK + 64)])
            else:
                block = _c(e, "malloc", PTR, [I64], e.c(BLOCK + 64))
            start = e.b.sub(e.b.and_(e.b.add(e.b.ptrtoint(block, I64), e.c(HEADER + 31)), e.c(-32)), e.c(HEADER))
            e.b.store(e.b.inttoptr(start, PTR), next_)
            e.b.store(e.at(block, BLOCK, I8), end)
        if serves:
            from .webserver import _g
            e.choose(e.b.icmp_signed("!=", e.b.load(_g(rt, "on"), typ=I64), e.c(0)),
                     lambda: e.helper("alk_scope_more"), new_block)
        else:
            new_block()
    base = e.b.load(next_, typ=PTR)
    e.b.store(e.at(base, need, I8), next_)
    e.b.store(size, base)
    e.ret(e.at(base, HEADER, I8))


@_helper("alk_calloc", PTR, I64, I64)
def _calloc(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    size = e.b.mul(fn.args[0], fn.args[1])
    piece = e.helper("alk_alloc", size)
    _c(e, "memset", PTR, [PTR, I32, I64], piece, e.c(0, I32), size)
    e.ret(piece)


@_helper("alk_realloc", PTR, PTR, I64)
def _realloc(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    piece, size = fn.args
    with e.when(e.b.icmp_unsigned("==", piece, ir.Constant(PTR, None))):
        e.ret(e.helper("alk_alloc", size))
    held = e.b.load(_header(e, piece), typ=I64)
    with e.when(e.b.icmp_signed("!=", e.b.and_(held, e.c(LARGE_FLAG)), e.c(0))):
        with e.when(e.b.icmp_signed(">", size, e.c(LARGE))):  # large stays large: the C library's realloc
            base = _c(e, "realloc", PTR, [PTR, I64], _header(e, piece), e.b.add(size, e.c(HEADER)))
            e.b.store(e.b.or_(size, e.c(LARGE_FLAG)), base)
            e.ret(e.at(base, HEADER, I8))
    old = e.b.and_(held, e.c(~LARGE_FLAG))
    next_, end = _arena(rt)
    old_end = e.at(_header(e, piece), e.b.and_(e.b.add(old, e.c(HEADER + ALIGN - 1)), e.c(-ALIGN)), I8)
    new_end = e.at(_header(e, piece), e.b.and_(e.b.add(size, e.c(HEADER + ALIGN - 1)), e.c(-ALIGN)), I8)
    last = e.b.and_(e.b.icmp_unsigned("==", old_end, e.b.load(next_, typ=PTR)),
                    e.b.icmp_signed("==", e.b.and_(held, e.c(LARGE_FLAG)), e.c(0)))
    fits = e.b.icmp_unsigned("<=", e.b.ptrtoint(new_end, I64), e.b.ptrtoint(e.b.load(end, typ=PTR), I64))
    # growing past WIDE from a place that isn't on a 32-byte boundary: move (once) to one that is, instead
    misplaced = e.b.and_(e.b.icmp_signed(">=", size, e.c(WIDE)),
                         e.b.icmp_unsigned("!=", e.b.and_(e.b.ptrtoint(piece, I64), e.c(31)), e.c(0)))
    in_place = e.b.and_(e.b.and_(e.b.and_(last, fits), e.b.icmp_signed("<=", size, e.c(LARGE))), e.b.not_(misplaced))
    with e.when(in_place):  # grow in place
        e.b.store(new_end, next_)
        e.b.store(size, _header(e, piece))
        e.ret(piece)
    moved = e.helper("alk_alloc", size)
    kept = e.b.select(e.b.icmp_signed("<", old, size), old, size)
    _c(e, "memcpy", PTR, [PTR, PTR, I64], moved, piece, kept)
    with e.when(e.b.icmp_signed("!=", e.b.and_(held, e.c(LARGE_FLAG)), e.c(0))):
        _c(e, "free", VOID, [PTR], _header(e, piece))
    e.ret(moved)


@_helper("alk_free", VOID, PTR)
def _free(rt: Runtime, fn: ir.Function) -> None:
    """Only large pieces are given back (the others are part of a block that lives as long as the program)."""
    e = Emit(rt, fn)
    piece = fn.args[0]
    with e.when(e.b.icmp_unsigned("!=", piece, ir.Constant(PTR, None))):
        held = e.b.load(_header(e, piece), typ=I64)
        with e.when(e.b.icmp_signed("!=", e.b.and_(held, e.c(LARGE_FLAG)), e.c(0))):
            _c(e, "free", VOID, [PTR], _header(e, piece))
    e.ret()


@_helper("alk_strdup", PTR, PTR)
def _strdup(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    size = e.b.add(_c(e, "strlen", I64, [PTR], fn.args[0]), e.c(1))
    copy = e.helper("alk_alloc", size)
    _c(e, "memcpy", PTR, [PTR, PTR, I64], copy, fn.args[0], size)
    e.ret(copy)


ALLOCATION = {"malloc": "alk_alloc", "calloc": "alk_calloc", "realloc": "alk_realloc", "free": "alk_free",
              "_strdup": "alk_strdup"}


# --- Output -------------------------------------------------------------------------------------

def _out(rt: Runtime):
    """The output buffer, how much of it is used, whether the output is the console (1), not (2), or unknown
    yet (0), and the lock around them."""
    return (rt.global_value("alk.out", PTR), rt.global_value("alk.out_used", I64),
            rt.global_value("alk.out_console", I64), rt.global_value("alk.out_lock", PTR))


def _write_now(e: Emit, data: ir.Value, size: ir.Value) -> None:
    handle = _c(e, "GetStdHandle", PTR, [I32], e.c(STD_OUTPUT_HANDLE, I32))
    written = e.var(I32, 0)
    _c(e, "WriteFile", I32, [PTR, PTR, I32, PTR, PTR], handle, data, e.b.trunc(size, I32), written,
       ir.Constant(PTR, None))


def _flush_locked(e: Emit) -> None:
    buffer, used, _, _ = _out(e.rt)
    with e.when(e.b.icmp_signed(">", e.b.load(used, typ=I64), e.c(0))):
        _write_now(e, e.b.load(buffer, typ=PTR), e.b.load(used, typ=I64))
        e.b.store(e.c(0), used)


@_helper("alk_out_flush", VOID)
def _out_flush(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    _, _, _, lock = _out(rt)
    _c(e, "AcquireSRWLockExclusive", VOID, [PTR], lock)
    _flush_locked(e)
    _c(e, "ReleaseSRWLockExclusive", VOID, [PTR], lock)
    e.ret()


@_helper("alk_out_ready", VOID)
def _out_ready(rt: Runtime, fn: ir.Function) -> None:
    """The first time: make the buffer, learn whether the output is the console, and flush it when the
    program ends."""
    e = Emit(rt, fn)
    buffer, _, console, _ = _out(rt)
    e.b.store(_c(e, "malloc", PTR, [I64], e.c(OUT_BUFFER)), buffer)
    handle = _c(e, "GetStdHandle", PTR, [I32], e.c(STD_OUTPUT_HANDLE, I32))
    kind = _c(e, "GetFileType", I32, [PTR], handle)
    e.b.store(e.b.select(e.b.icmp_signed("==", kind, e.c(FILE_TYPE_CHAR, I32)), e.c(1), e.c(2)), console)
    _c(e, "atexit", I32, [PTR], rt.helper("alk_out_flush"))
    e.ret()


@_helper("alk_out_write", VOID, PTR, I64, BOOL)
def _out_write(rt: Runtime, fn: ir.Function) -> None:
    """Show these bytes (and a line ending after them, if asked)."""
    e = Emit(rt, fn)
    data, size, line_end = fn.args
    if rt.target == "web":  # a page shows what the C library writes (see backend/web.py)
        from .helpers import _stream
        out = _stream(rt, e.b, 1)
        _c(e, "fwrite", I64, [PTR, I64, I64, PTR], data, e.c(1), size, out)
        with e.when(line_end):
            _c(e, "fputc", I32, [I32, PTR], e.c(10, I32), out)
        e.ret()
        return
    buffer, used, console, lock = _out(rt)
    _c(e, "AcquireSRWLockExclusive", VOID, [PTR], lock)
    with e.when(e.b.icmp_signed("==", e.b.load(console, typ=I64), e.c(0))):
        e.helper("alk_out_ready")
    total = e.b.add(size, e.b.zext(line_end, I64))
    with e.when(e.b.icmp_signed(">", e.b.add(e.b.load(used, typ=I64), total), e.c(OUT_BUFFER))):
        _flush_locked(e)

    def too_big():
        _write_now(e, data, size)
        with e.when(line_end):
            _write_now(e, e.rt.text("\n"), e.c(1))

    def into_buffer():
        at = e.at(e.b.load(buffer, typ=PTR), e.b.load(used, typ=I64), I8)
        _c(e, "memcpy", PTR, [PTR, PTR, I64], at, data, size)
        with e.when(line_end):
            e.store(e.c(10, I8), at, size, I8)
        e.b.store(e.b.add(e.b.load(used, typ=I64), total), used)

    e.choose(e.b.icmp_signed(">", total, e.c(OUT_BUFFER)), too_big, into_buffer)
    with e.when(e.b.icmp_signed("==", e.b.load(console, typ=I64), e.c(1))):  # the console: show it now
        _flush_locked(e)
    _c(e, "ReleaseSRWLockExclusive", VOID, [PTR], lock)
    e.ret()


@_helper("alk_out_line", VOID, PTR)
def _out_line(rt: Runtime, fn: ir.Function) -> None:
    """Show text and a new line (what puts did)."""
    e = Emit(rt, fn)
    e.helper("alk_out_write", fn.args[0], _c(e, "strlen", I64, [PTR], fn.args[0]), e.c(1, BOOL))
    e.ret()


@_helper("alk_out_text", VOID, PTR)
def _out_text(rt: Runtime, fn: ir.Function) -> None:
    """Show text, without a new line."""
    e = Emit(rt, fn)
    e.helper("alk_out_write", fn.args[0], _c(e, "strlen", I64, [PTR], fn.args[0]), e.c(0, BOOL))
    e.ret()


@_helper("alk_flush_everything", I32, PTR)
def _flush_everything(rt: Runtime, fn: ir.Function) -> None:
    """fflush: what the program showed first (Alankar's buffer), then the C library's."""
    e = Emit(rt, fn)
    e.helper("alk_out_flush")
    e.ret(_c(e, "fflush", I32, [PTR], fn.args[0]))


@_helper("alk_exit", VOID, I32)
def _exit(rt: Runtime, fn: ir.Function) -> None:
    fn.attributes.add("noreturn")
    e = Emit(rt, fn)
    if rt.target == "web":
        _c(e, "exit", VOID, [I32], fn.args[0])  # (it runs alk_out_flush, registered with atexit)
        e.b.unreachable()
        return
    # What the program showed and wrote is written out, then the process ends at once. (The C library's exit
    # also takes itself apart, and a thread still running at the same time, as when one thread stops the
    # program while another waits, could crash in what was taken apart.)
    e.helper("alk_out_flush")
    e.helper("alk_files_settle")
    _c(e, "fflush", I32, [PTR], ir.Constant(PTR, None))
    e.outside("ExitProcess", VOID, [I32], e.b.trunc(fn.args[0], I32) if fn.args[0].type != I32 else fn.args[0])
    e.b.unreachable()


@_helper("alk_whole_text", PTR, I64)
def _whole_text(rt: Runtime, fn: ir.Function) -> None:
    """A whole number as text, digit by digit (no sprintf)."""
    e = Emit(rt, fn)
    n = fn.args[0]
    digits = e.helper("alk_alloc", e.c(24))
    at = e.var(I64, 23)
    e.store(e.c(0, I8), digits, 23, I8)
    negative = e.b.icmp_signed("<", n, e.c(0))
    left = e.var(I64, e.b.select(negative, e.b.sub(e.c(0), n), n))  # (as unsigned: the smallest one works too)

    def digit():
        e.add_to(at, -1)
        e.store(e.b.trunc(e.b.add(e.b.urem(e.get(left), e.c(10)), e.c(48)), I8), digits, e.get(at), I8)
        e.set(left, e.b.udiv(e.get(left), e.c(10)))

    digit()
    e.loop(lambda: e.b.icmp_unsigned("!=", e.get(left), e.c(0)), digit)
    with e.when(negative):
        e.add_to(at, -1)
        e.store(e.c(ord("-"), I8), digits, e.get(at), I8)
    e.ret(e.at(digits, e.get(at), I8))


@_helper("alk_putchar", I32, I32)
def _putchar(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    letter = e.var(I8, e.b.trunc(fn.args[0], I8))
    e.helper("alk_out_write", letter, e.c(1), e.c(0, BOOL))
    e.ret(fn.args[0])


def _printf(rt: Runtime, fn: ir.Function) -> None:
    """printf, into Alankar's output: the text is made with vsnprintf, then shown."""
    e = Emit(rt, fn)
    va_start = rt.c_function("llvm.va_start.p0", VOID, [PTR])
    va_end = rt.c_function("llvm.va_end.p0", VOID, [PTR])
    if rt.target == "linux":  # (x86-64's System V va_list: a structure of 24 bytes, given by where it is)
        values = e.b.alloca(ir.ArrayType(ir.LiteralStructType([I32, I32, PTR, PTR]), 1))
        given = values
    else:  # (Windows' va_list: a pointer to the values)
        values = e.var(PTR)
        given = None
    e.b.call(va_start, [values])
    size = 8192
    text = e.helper("alk_alloc", e.c(size))
    made = _c(e, "vsnprintf", I32, [PTR, I64, PTR, PTR], text, e.c(size), fn.args[0],
              given if given is not None else e.get(values))
    e.b.call(va_end, [values])
    length = e.b.select(e.b.icmp_signed(">", made, e.c(size - 1, I32)), e.c(size - 1), e.b.sext(made, I64))
    e.helper("alk_out_write", text, e.b.select(e.b.icmp_signed("<", length, e.c(0)), e.c(0), length), e.c(0, BOOL))
    e.ret(made)


def _register_printf():
    from .helpers import _HELPERS
    _HELPERS["alk_printf"] = (ir.FunctionType(I32, [PTR], var_arg=True), _printf)


_register_printf()

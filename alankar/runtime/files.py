"""Writing and reading files quickly, with Windows itself rather than the C library.

Adding lines: 'add ... to the end of the file results.txt' said many times. Opening a file, adding one line and
closing it again costs far more than adding the line, so the file a program adds to is kept open behind the
scenes, with Alankar's own 64 KB buffer, while it keeps adding to it. It is written out and closed as soon as
anything else could look at it: when the program reads a file, lists a folder, checks whether a file exists,
deletes a file, replaces a file ('write ... to the file'), adds to a different file, runs another program, or
ends (also when it stops with a message). So what a program does is exactly what it did before: only faster.

Reading a file: its size is asked for, and it is read in one go.

File names are UTF-8, given to Windows as UTF-16, so names in any language work. A lock keeps steps running at
the same time from adding at once.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, I32, I64, I8, PTR, VOID
from .helpers import _HELPERS, Runtime, _helper
from .more import _wide

BUFFER = 1 << 16
GENERIC_READ, FILE_APPEND_DATA = 0x80000000, 0x4
SHARE_ALL = 0x7                    # others may read, write and delete it meanwhile
OPEN_EXISTING, OPEN_ALWAYS = 3, 4
NORMAL = 0x80
INVALID = -1


def _kept(rt: Runtime):
    """The file kept open (a Windows handle, or null), its path, its buffer, how much of it is used, and the
    lock around them."""
    return (rt.global_value("alk.kept_file", PTR), rt.global_value("alk.kept_path", PTR),
            rt.global_value("alk.kept_buffer", PTR), rt.global_value("alk.kept_used", I64),
            rt.global_value("alk.kept_lock", PTR))


def _write_out(e: Emit) -> None:
    """(with the lock held) Write what the buffer holds to the file."""
    file, _, buffer, used, _ = _kept(e.rt)
    with e.when(e.b.icmp_signed(">", e.b.load(used, typ=I64), e.c(0))):
        written = e.var(I32, 0)
        e.outside("WriteFile", I32, [PTR, PTR, I32, PTR, PTR], e.b.load(file, typ=PTR), e.b.load(buffer, typ=PTR),
                  e.b.trunc(e.b.load(used, typ=I64), I32), written, ir.Constant(PTR, None))
        e.b.store(e.c(0), used)


def _close_kept(e: Emit) -> None:
    """(with the lock held)"""
    file, path, _, _, _ = _kept(e.rt)
    with e.when(e.b.icmp_unsigned("!=", e.b.load(file, typ=PTR), ir.Constant(PTR, None))):
        _write_out(e)
        e.outside("CloseHandle", I32, [PTR], e.b.load(file, typ=PTR))
        e.b.store(ir.Constant(PTR, None), file)
        e.b.store(ir.Constant(PTR, None), path)


@_helper("alk_files_settle", VOID)
def _settle(rt: Runtime, fn: ir.Function) -> None:
    """Write out and close the file kept open, if there is one: something else may look at it now."""
    e = Emit(rt, fn)
    file, _, _, _, lock = _kept(rt)
    with e.when(e.b.icmp_unsigned("!=", e.b.load(file, typ=PTR), ir.Constant(PTR, None))):
        e.outside("AcquireSRWLockExclusive", VOID, [PTR], lock)
        _close_kept(e)
        e.outside("ReleaseSRWLockExclusive", VOID, [PTR], lock)
    e.ret()


@_helper("alk_write_file", BOOL, PTR, PTR, I64)
def _write_file(rt: Runtime, fn: ir.Function) -> None:
    """Write the text and a line ending: replace the file, or (append 1) add to its end, through the file kept
    open. If it can't be written: fail."""
    e = Emit(rt, fn)
    path, text, append = fn.args
    if rt.target == "web":  # (a page has no files of its own: the C library says so)
        e.ret(e.helper("alk_write_file_now", path, text, append))
        return
    with e.when(e.b.icmp_signed("!=", append, e.c(1))):  # replacing a file: as before, once
        e.helper("alk_files_settle")
        e.ret(e.helper("alk_write_file_now", path, text, append))
    file, kept_path, buffer, used, lock = _kept(rt)
    e.outside("AcquireSRWLockExclusive", VOID, [PTR], lock)
    same = e.var(BOOL, 0)
    with e.when(e.b.icmp_unsigned("!=", e.b.load(file, typ=PTR), ir.Constant(PTR, None))):
        e.set(same, e.b.icmp_signed("==", e.outside("strcmp", I32, [PTR, PTR], e.b.load(kept_path, typ=PTR), path),
                                    e.c(0, I32)))
    with e.when(e.b.not_(e.get(same))):  # another file (or none yet): open this one, and keep it open
        _close_kept(e)
        handle = e.outside("CreateFileW", PTR, [PTR, I32, I32, PTR, I32, I32, PTR], _wide(e, path),
                           e.c(FILE_APPEND_DATA, I32), e.c(SHARE_ALL, I32), ir.Constant(PTR, None),
                           e.c(OPEN_ALWAYS, I32), e.c(NORMAL, I32), ir.Constant(PTR, None))
        with e.when(e.b.icmp_signed("==", e.b.ptrtoint(handle, I64), e.c(INVALID))):
            e.outside("ReleaseSRWLockExclusive", VOID, [PTR], lock)
            e.fail(e.helper("alk_join", e.helper("alk_join", e.text("I couldn't write to the file "), path),
                            e.text(".")))
            e.ret(e.c(0, BOOL))
        with e.when(e.b.icmp_unsigned("==", e.b.load(buffer, typ=PTR), ir.Constant(PTR, None))):
            e.b.store(e.malloc(BUFFER), buffer)
            e.outside("atexit", I32, [PTR], rt.helper("alk_files_settle"))  # written out when the program ends
        e.b.store(handle, file)
        e.b.store(e.outside("_strdup", PTR, [PTR], path), kept_path)
    size = e.outside("strlen", I64, [PTR], text)
    with e.when(e.b.icmp_signed(">", e.b.add(e.b.add(e.b.load(used, typ=I64), size), e.c(1)), e.c(BUFFER))):
        _write_out(e)

    def too_big():  # a line longer than the buffer: straight to the file
        written = e.var(I32, 0)
        for data, length in ((text, size), (e.text("\n"), e.c(1))):
            e.outside("WriteFile", I32, [PTR, PTR, I32, PTR, PTR], e.b.load(file, typ=PTR), data,
                      e.b.trunc(length, I32), written, ir.Constant(PTR, None))

    def into_buffer():
        at = e.at(e.b.load(buffer, typ=PTR), e.b.load(used, typ=I64), I8)
        e.outside("memcpy", PTR, [PTR, PTR, I64], at, text, size)
        e.store(e.c(10, I8), at, size, I8)
        e.b.store(e.b.add(e.b.load(used, typ=I64), e.b.add(size, e.c(1))), used)

    e.choose(e.b.icmp_signed(">=", size, e.c(BUFFER)), too_big, into_buffer)
    e.outside("ReleaseSRWLockExclusive", VOID, [PTR], lock)
    e.ret(e.c(1, BOOL))


@_helper("alk_read_file_now", PTR, PTR)
def _read_file(rt: Runtime, fn: ir.Function) -> None:
    """All the text in a file, without its last line ending, read in one go. If it can't be read: fail."""
    e = Emit(rt, fn)
    path = fn.args[0]
    if rt.target == "web":
        e.ret(e.helper("alk_read_file_c", path))
        return
    handle = e.outside("CreateFileW", PTR, [PTR, I32, I32, PTR, I32, I32, PTR], _wide(e, path),
                       e.c(GENERIC_READ, I32), e.c(SHARE_ALL, I32), ir.Constant(PTR, None), e.c(OPEN_EXISTING, I32),
                       e.c(NORMAL, I32), ir.Constant(PTR, None))
    with e.when(e.b.icmp_signed("==", e.b.ptrtoint(handle, I64), e.c(INVALID))):
        e.fail(e.helper("alk_join", e.helper("alk_join", e.text("I couldn't read the file "), path),
                        e.text(": it doesn't exist, or can't be opened.")))
        e.ret(e.text(""))
    size = e.var(I64, 0)
    e.outside("GetFileSizeEx", I32, [PTR, PTR], handle, size)
    text = e.malloc(e.b.add(e.get(size), e.c(1)))
    total, got = e.var(I64, 0), e.var(I32, 0)
    going = e.var(BOOL, 1)

    def read():
        wanted = e.b.sub(e.get(size), e.get(total))
        part = e.b.select(e.b.icmp_signed(">", wanted, e.c(1 << 30)), e.c(1 << 30), wanted)
        worked = e.outside("ReadFile", I32, [PTR, PTR, I32, PTR, PTR], handle, e.at(text, e.get(total), I8),
                           e.b.trunc(part, I32), got, ir.Constant(PTR, None))
        e.add_to(total, e.b.zext(e.get(got), I64))
        with e.when(e.b.or_(e.b.icmp_signed("==", worked, e.c(0, I32)), e.b.icmp_signed("==", e.get(got), e.c(0, I32)))):
            e.set(going, e.c(0, BOOL))

    e.loop(lambda: e.b.and_(e.get(going), e.b.icmp_signed("<", e.get(total), e.get(size))), read)
    e.outside("CloseHandle", I32, [PTR], handle)
    length = e.var(I64, e.get(total))
    for ending in (10, 13):  # drop a final \n, then a \r before it
        has = e.b.icmp_signed(">", e.get(length), e.c(0))
        last = e.load(text, e.b.select(has, e.b.sub(e.get(length), e.c(1)), e.c(0)), I8)
        with e.when(e.b.and_(has, e.b.icmp_unsigned("==", last, e.c(ending, I8)))):
            e.add_to(length, -1)
    e.store(e.c(0, I8), text, e.get(length), I8)
    e.ret(text)


# Everything else that could look at the file: settle it first.
_SETTLE_FIRST = ("alk_read_file", "alk_folder_files", "alk_path_exists", "alk_make_folder", "alk_delete_file",
                 "alk_delete_file_permanently", "alk_copy_file", "alk_copy_file_replacing",
                 "alk_run_program", "alk_log_to")


def _settling(name: str, signature: ir.FunctionType):
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        b.call(rt.helper("alk_files_settle"), [])
        answer = b.call(rt.helper(name + "_now"), list(fn.args))
        b.ret_void() if isinstance(signature.return_type, ir.VoidType) else b.ret(answer)
    return body


for _name in _SETTLE_FIRST:
    _signature, _body = _HELPERS[_name]
    _HELPERS[_name + "_c"] = (_signature, _body)  # (the C library's way, kept for the web)
    if _name + "_now" not in _HELPERS:
        _HELPERS[_name + "_now"] = (_signature, _body)
    _HELPERS[_name] = (_signature, _settling(_name, _signature))

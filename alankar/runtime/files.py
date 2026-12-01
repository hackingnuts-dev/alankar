"""Writing files quickly: 'add ... to the end of the file results.txt' said many times.

Opening a file, adding one line and closing it again costs far more than adding the line, so the file a
program adds to is kept open behind the scenes, with a large buffer, while it keeps adding to it. It is flushed
and closed as soon as anything else could look at it: when the program reads a file, lists a folder, checks
whether a file exists, deletes a file, replaces a file ('write ... to the file'), adds to a different file,
runs another program, or ends (the C runtime flushes every open file when a program finishes, even when it
stops with a message). So what a program does is exactly what it did before: only faster.

A lock keeps steps running at the same time from adding to it at once.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, I32, I64, PTR, VOID
from .helpers import _HELPERS, Runtime, _helper

BUFFER = 1 << 16  # 64 KB: what is written before the operating system is asked to write it


def _kept(rt: Runtime) -> tuple[ir.GlobalVariable, ir.GlobalVariable, ir.GlobalVariable]:
    """The file kept open, its path, and the lock around them."""
    return (rt.global_value("alk.kept_file", PTR), rt.global_value("alk.kept_path", PTR),
            rt.global_value("alk.kept_lock", PTR))


def _close_kept(e: Emit) -> None:
    """(with the lock held)"""
    file, path, _ = _kept(e.rt)
    with e.when(e.b.icmp_unsigned("!=", e.b.load(file, typ=PTR), ir.Constant(PTR, None))):
        e.outside("fclose", I32, [PTR], e.b.load(file, typ=PTR))
        e.outside("free", VOID, [PTR], e.b.load(path, typ=PTR))
        e.b.store(ir.Constant(PTR, None), file)
        e.b.store(ir.Constant(PTR, None), path)


@_helper("alk_files_settle", VOID)
def _settle(rt: Runtime, fn: ir.Function) -> None:
    """Flush and close the file kept open, if there is one: something else may look at it now."""
    e = Emit(rt, fn)
    file, _, lock = _kept(rt)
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
    with e.when(e.b.icmp_signed("!=", append, e.c(1))):  # replacing a file: as before, once
        e.helper("alk_files_settle")
        e.ret(e.helper("alk_write_file_now", path, text, append))
    file, kept_path, lock = _kept(rt)
    e.outside("AcquireSRWLockExclusive", VOID, [PTR], lock)
    open_now = e.b.load(file, typ=PTR)
    same = e.var(BOOL, 0)
    with e.when(e.b.icmp_unsigned("!=", open_now, ir.Constant(PTR, None))):
        e.set(same, e.b.icmp_signed("==", e.outside("strcmp", I32, [PTR, PTR], e.b.load(kept_path, typ=PTR), path),
                                    e.c(0, I32)))
    with e.when(e.b.not_(e.get(same))):  # another file (or none yet): open this one, and keep it open
        _close_kept(e)
        handle = e.outside("fopen", PTR, [PTR, PTR], path, e.text("ab"))
        with e.when(e.b.icmp_unsigned("==", handle, ir.Constant(PTR, None))):
            e.outside("ReleaseSRWLockExclusive", VOID, [PTR], lock)
            e.fail(e.helper("alk_join", e.helper("alk_join", e.text("I couldn't write to the file "), path),
                            e.text(".")))
            e.ret(e.c(0, BOOL))
        e.outside("setvbuf", I32, [PTR, PTR, I32, I64], handle, ir.Constant(PTR, None), e.c(0, I32), e.c(BUFFER))
        e.b.store(handle, file)
        e.b.store(e.outside("_strdup", PTR, [PTR], path), kept_path)
    open_now = e.b.load(file, typ=PTR)
    e.outside("fputs", I32, [PTR, PTR], text, open_now)
    e.outside("fputc", I32, [I32, PTR], e.c(10, I32), open_now)
    e.outside("ReleaseSRWLockExclusive", VOID, [PTR], lock)
    e.ret(e.c(1, BOOL))


# Everything else that could look at the file: settle it first.
_SETTLE_FIRST = ("alk_read_file", "alk_folder_files", "alk_path_exists", "alk_make_folder", "alk_delete_file",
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
    _HELPERS[_name + "_now"] = (_signature, _body)
    _HELPERS[_name] = (_signature, _settling(_name, _signature))

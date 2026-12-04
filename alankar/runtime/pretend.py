"""Runtime helpers for mocking: 'while testing, pretend the file notes.txt says "hi"'.

Only programs built by 'alankar test' that pretend something use these. The translator then uses the
"_or_pretend" version of each tool that reaches outside the program (reading and writing files, getting web
pages, asking the AI), which looks in the table of pretend things first, and only goes outside if the thing
isn't there. A pretend file is a file only in memory: writing to it, adding to it and deleting it change the
pretend one, and the real disk is never touched.

The table: room for MAX entries of three 8-byte slots (what kind of thing, which one, and what it holds;
null when a pretend file has been deleted).
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper

MAX = 256


def _table(e: Emit) -> tuple[ir.Value, ir.Value]:
    table = e.rt.global_value("alk.pretends", PTR)
    with e.when(e.b.icmp_unsigned("==", e.b.load(table, typ=PTR), ir.Constant(PTR, None))):
        e.b.store(e.outside("calloc", PTR, [I64, I64], e.c(MAX * 3), e.c(8)), table)
    return e.b.load(table, typ=PTR), e.rt.global_value("alk.pretend_count", I64)


def _find(e: Emit, kind: ir.Value, key: ir.Value) -> ir.Value:
    """The entry's number in the table, or -1."""
    table, count = _table(e)
    found = e.var(I64, -1)
    same = lambda a, b: e.b.icmp_signed("==", e.outside("strcmp", I32, [PTR, PTR], a, b), e.c(0, I32))
    with e.counting(0, e.b.load(count, typ=I64)) as i:
        entry = e.b.mul(i, e.c(3))
        is_it = e.b.and_(same(e.b.inttoptr(e.load(table, entry), PTR), kind),
                         same(e.b.inttoptr(e.load(table, e.b.add(entry, e.c(1))), PTR), key))
        with e.when(is_it):
            e.set(found, i)
    return e.get(found)


def _holds(e: Emit, number: ir.Value) -> ir.Value:
    table, _ = _table(e)
    return e.b.inttoptr(e.load(table, e.b.add(e.b.mul(number, e.c(3)), e.c(2))), PTR)


def _set_holds(e: Emit, number: ir.Value, value: ir.Value) -> None:
    table, _ = _table(e)
    e.store(e.b.ptrtoint(value, I64), table, e.b.add(e.b.mul(number, e.c(3)), e.c(2)))


@_helper("alk_pretend", VOID, PTR, PTR, PTR)
def _pretend(rt: Runtime, fn: ir.Function) -> None:
    """From now on, this kind of thing ('file', 'page', 'ai') called key holds value."""
    e = Emit(rt, fn)
    kind, key, value = fn.args
    number = _find(e, kind, key)
    with e.when(e.b.icmp_signed(">=", number, e.c(0))):
        _set_holds(e, number, value)
        e.ret()
    table, count = _table(e)
    at = e.b.load(count, typ=I64)
    with e.when(e.b.icmp_signed(">=", at, e.c(MAX))):
        e.stop(e.text(f"A test can pretend at most {MAX} things."))
    for slot, value_ in enumerate((kind, key, value)):
        e.store(e.b.ptrtoint(value_, I64), table, e.b.add(e.b.mul(at, e.c(3)), e.c(slot)))
    e.b.store(e.b.add(at, e.c(1)), count)
    e.ret()


@_helper("alk_pretended", PTR, PTR, PTR)
def _pretended(rt: Runtime, fn: ir.Function) -> None:
    """What the pretend thing holds, or null if there is none (or it was deleted)."""
    e = Emit(rt, fn)
    number = _find(e, *fn.args)
    with e.when(e.b.icmp_signed("<", number, e.c(0))):
        e.ret(ir.Constant(PTR, None))
    e.ret(_holds(e, number))


@_helper("alk_is_pretended", BOOL, PTR, PTR)
def _is_pretended(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(e.b.icmp_signed(">=", _find(e, *fn.args), e.c(0)))


def _file(e: Emit, path: ir.Value) -> tuple[ir.Value, ir.Value]:
    """(is it a pretend file, what it holds or null)"""
    return e.helper("alk_is_pretended", e.text("file"), path), e.helper("alk_pretended", e.text("file"), path)


@_helper("alk_read_file_or_pretend", PTR, PTR)
def _read_file_or_pretend(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    path = fn.args[0]
    pretended, holds = _file(e, path)
    with e.when(pretended):
        with e.when(e.b.icmp_unsigned("==", holds, ir.Constant(PTR, None))):
            e.fail(e.format("I couldn't read the file %s: it doesn't exist, or can't be opened.", path, size=4200))
            e.ret(e.text(""))
        e.ret(e.outside("_strdup", PTR, [PTR], holds))
    e.ret(e.helper("alk_read_file", path))


@_helper("alk_write_file_or_pretend", BOOL, PTR, PTR, I64)
def _write_file_or_pretend(rt: Runtime, fn: ir.Function) -> None:
    """A pretend file is written in memory: replaced, or (append 1) one more line at its end."""
    e = Emit(rt, fn)
    path, text, append = fn.args
    pretended, holds = _file(e, path)
    with e.when(pretended):
        keeps = e.b.and_(e.b.icmp_signed("==", append, e.c(1)), e.b.icmp_unsigned("!=", holds, ir.Constant(PTR, None)))
        new = e.var(PTR, e.outside("_strdup", PTR, [PTR], text))
        with e.when(keeps):
            with e.when(e.b.icmp_unsigned("!=", e.b.load(holds, typ=I8), e.c(0, I8))):
                e.set(new, e.helper("alk_join", e.helper("alk_join", holds, e.text("\n")), text))
        e.helper("alk_pretend", e.text("file"), path, e.get(new))
        e.ret(e.c(1, BOOL))
    e.ret(e.helper("alk_write_file", path, text, append))


@_helper("alk_path_exists_or_pretend", BOOL, PTR, I64)
def _path_exists_or_pretend(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    path, folder = fn.args
    pretended, holds = _file(e, path)
    with e.when(e.b.and_(pretended, e.b.icmp_signed("==", folder, e.c(0)))):
        e.ret(e.b.icmp_unsigned("!=", holds, ir.Constant(PTR, None)))
    e.ret(e.helper("alk_path_exists", path, folder))


def _deleting(really: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        _delete_file_or_pretend(rt, fn, really)
    return body


@_helper("alk_delete_file_or_pretend", BOOL, PTR)
def _delete_to_bin_or_pretend(rt: Runtime, fn: ir.Function) -> None:
    _delete_file_or_pretend(rt, fn, "alk_delete_file")


_helper("alk_delete_file_permanently_or_pretend", BOOL, PTR)(_deleting("alk_delete_file_permanently"))


def _delete_file_or_pretend(rt: Runtime, fn: ir.Function, really: str) -> None:
    e = Emit(rt, fn)
    path = fn.args[0]
    pretended, holds = _file(e, path)
    with e.when(pretended):
        with e.when(e.b.icmp_unsigned("==", holds, ir.Constant(PTR, None))):
            e.fail(e.format("I couldn't delete the file '%s': it doesn't exist, or can't be deleted.", path,
                            size=4200))
            e.ret(e.c(0, BOOL))
        e.helper("alk_pretend", e.text("file"), path, ir.Constant(PTR, None))
        e.ret(e.c(1, BOOL))
    e.ret(e.helper(really, path))


@_helper("alk_get_page_or_pretend", PTR, PTR)
def _get_page_or_pretend(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    holds = e.helper("alk_pretended", e.text("page"), fn.args[0])
    with e.when(e.b.icmp_unsigned("!=", holds, ir.Constant(PTR, None))):
        e.ret(e.outside("_strdup", PTR, [PTR], holds))
    e.ret(e.helper("alk_get_page", fn.args[0]))


@_helper("alk_ask_ai_or_pretend", PTR, PTR)
def _ask_ai_or_pretend(rt: Runtime, fn: ir.Function) -> None:
    """The pretend answer to this question, or else the pretend answer to any question, or else the AI's."""
    e = Emit(rt, fn)
    for key in (fn.args[0], e.text("")):
        holds = e.helper("alk_pretended", e.text("ai"), key)
        with e.when(e.b.icmp_unsigned("!=", holds, ir.Constant(PTR, None))):
            e.ret(e.outside("_strdup", PTR, [PTR], holds))
    e.ret(e.helper("alk_ask_ai", fn.args[0]))

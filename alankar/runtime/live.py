"""Runtime: live connections (WebSocket). On Windows, the web bridge's alkw_live_... (web_bridge.c: WinHTTP for the
program's own connections, the website's sockets for those to it); in a page, the page's alkp_live_...
(page_web.js: the browser's WebSocket). A connection is held as its number."""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit
from .games import _calling
from .helpers import I32, I64, PTR, VOID, Runtime, _helper
from .webserver import _text_back


def _side(rt: Runtime) -> str:
    return "alkp" if rt.target == "web" else "alkw"


def _forward(tool: str, params: list):
    """A helper that calls alkw_live_<tool> (or, in a page, alkp_live_<tool>), which gives nothing back."""
    def body(rt: Runtime, fn: ir.Function) -> None:
        _calling(f"{_side(rt)}_live_{tool}", BOOL, params, True)(rt, fn)
    return body


_helper("alk_live_send", BOOL, PTR, PTR)(_forward("send", [PTR, PTR]))
_helper("alk_live_close", BOOL, PTR)(_forward("close", [PTR]))
_helper("alk_web_live_send_all", BOOL, PTR, PTR)(_calling("alkw_live_send_all", BOOL, [PTR, PTR], True))
_helper("alk_web_live_message", PTR)(_text_back("alkw_live_message", []))  # (message: the program's own copy)


@_helper("alk_web_live_connection", PTR)
def _connection(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.call(rt.c_function("alkw_live_connection", PTR, []), []))


@_helper("alk_live_open", PTR, PTR)
def _open(rt: Runtime, fn: ir.Function) -> None:
    """open a live connection to ...: its number; if nothing answers, a failure (see 'try to')."""
    e = Emit(rt, fn)
    null = ir.Constant(PTR, None)
    if rt.target == "web":  # (the page waits for the browser to open it)
        failed = e.var(I32, 0)
        got = e.b.call(rt.c_function("alkp_live_open", PTR, [PTR, PTR]), [fn.args[0], failed])
        with e.when(e.b.icmp_signed("!=", e.get(failed), e.c(0, I32))):
            e.fail(got)
            e.ret(null)
        e.ret(got)
        return
    got = e.b.call(rt.c_function("alkw_live_open", PTR, [PTR]), [fn.args[0]])
    with e.when(e.b.icmp_unsigned("==", got, null)):
        e.fail(e.b.call(rt.helper("alk_strdup"), [e.b.call(rt.c_function("alkw_live_problem", PTR, []), [])]))
        e.ret(null)
    e.ret(got)


@_helper("alk_live_next", PTR, I64)
def _next(rt: Runtime, fn: ir.Function) -> None:
    """The connection the next message came on (waiting for one if fn.args[0] is 1), or none (0): every connection
    has closed (or, not waiting, none is there yet)."""
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.call(rt.c_function(f"{_side(rt)}_live_next", PTR, [I64]), [fn.args[0]]))


@_helper("alk_live_taken", PTR)
def _taken(rt: Runtime, fn: ir.Function) -> None:
    """message: the text of the message just taken (the program's own copy)."""
    _text_back(f"{_side(rt)}_live_taken", [])(rt, fn)


@_helper("alk_live_none", BOOL, PTR)
def _none(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.icmp_unsigned("==", fn.args[0], ir.Constant(PTR, None)))


@_helper("alk_live_same", BOOL, PTR, PTR)
def _same(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.icmp_unsigned("==", fn.args[0], fn.args[1]))


@_helper("alk_live_windowed", BOOL)
def _windowed(rt: Runtime, fn: ir.Function) -> None:
    """A program with a window: a message wakes the window's loop."""
    b = ir.IRBuilder(fn.append_basic_block())
    if rt.target != "web":
        b.call(rt.c_function("alkw_live_windowed", VOID, []), [])
    b.ret(ir.Constant(BOOL, 1))


__all__ = ["I64"]


@_helper("alk_send_page", PTR, PTR, PTR, I64)
def _send_page(rt: Runtime, fn: ir.Function) -> None:
    """'send booking to the page at "/book"': the answer's text, after sending the body there (as JSON when
    fn.args[2] is 1). No answer, or an error answer: a failure (see 'try to'), as with 'get the page at'."""
    e = Emit(rt, fn)
    null = ir.Constant(PTR, None)
    if rt.target == "web":  # (the page waits for the browser's fetch)
        failed = e.var(I32, 0)
        got = e.b.call(rt.c_function("alkp_send", PTR, [PTR, PTR, I64, PTR]), [*fn.args, failed])
        with e.when(e.b.icmp_signed("!=", e.get(failed), e.c(0, I32))):
            e.fail(got)
            e.ret(e.text(""))
        e.ret(got)
        return
    got = e.b.call(rt.c_function("alkw_send_page", PTR, [PTR, PTR, I64]), list(fn.args))
    with e.when(e.b.icmp_unsigned("==", got, null)):
        e.fail(e.b.call(rt.helper("alk_strdup"), [e.b.call(rt.c_function("alkw_send_problem", PTR, []), [])]))
        e.ret(e.text(""))
    copied = e.b.call(rt.helper("alk_strdup"), [got])
    e.b.call(rt.c_function("alkw_free", VOID, [PTR]), [got])
    e.ret(copied)

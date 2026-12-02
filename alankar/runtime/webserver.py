"""Runtime: the web pillar's website (alankar/bridges/web/web_bridge.c), and a request's own memory.

Each sentence is a small helper, alk_web_<tool>, that calls the bridge's alkw_<tool>. Text the bridge gives (the form's
fields, the request's path) is copied into the program's memory, so the program owns everything it holds.

A request's memory. Memory is handed out in order from blocks and never given back while a program runs (see
output.py), which suits a program that runs and ends, but not a website that answers requests for ever. So the steps
for a request use blocks of their own (scope begin), handed out afresh for each request (scope end): a request uses
memory, and the next request uses the same memory again. What outlives a request (a name of the program changed by
it, what it remembers) is made with the request's blocks set aside (scope pause and resume), so it goes in the
program's own blocks. Pieces too big for a block (over 64 KB) come from the C library while a request is answered, and
are given back with it.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit
from .games import _calling
from .helpers import I64, PTR, VOID, Runtime, _helper
from .output import BLOCK, HEADER, _arena, _c

# The scope's state (the program's main thread answers requests: one of each):
#   on            1 while a request's blocks are being handed out
#   paused        how many 'scope pause' are in effect
#   kept_next/end where the program's own blocks were (while the request's are handed out)
#   own_next/end  where the request's blocks were (while paused)
#   first, block  the request's blocks (each starts with the next one's address), and the one in use
#   large, large_count, large_room   big pieces handed out for the request, to give back
_STATE = {"on": I64, "paused": I64, "kept_next": PTR, "kept_end": PTR, "own_next": PTR, "own_end": PTR,
          "first": PTR, "block": PTR, "large": PTR, "large_count": I64, "large_room": I64}


def _g(rt: Runtime, name: str) -> ir.GlobalVariable:
    return rt.global_value(f"alk.scope.{name}", _STATE[name])


@_helper("alk_scope_more", VOID)
def _scope_more(rt: Runtime, fn: ir.Function) -> None:
    """The request's next block: the one after the block in use (made the first time it is needed)."""
    e = Emit(rt, fn)
    block = e.b.load(_g(rt, "block"), typ=PTR)
    after = e.var(PTR)
    e.choose(e.b.icmp_unsigned("==", block, ir.Constant(PTR, None)),
             lambda: e.set(after, e.b.load(_g(rt, "first"), typ=PTR)),
             lambda: e.set(after, e.b.load(block, typ=PTR)))
    with e.when(e.b.icmp_unsigned("==", e.get(after), ir.Constant(PTR, None))):
        made = _c(e, "malloc", PTR, [I64], e.c(BLOCK + 64 + 16))
        e.b.store(ir.Constant(PTR, None), made)
        e.choose(e.b.icmp_unsigned("==", block, ir.Constant(PTR, None)),
                 lambda: e.b.store(made, _g(rt, "first")),
                 lambda: e.b.store(made, block))
        e.set(after, made)
    chosen = e.get(after)
    e.b.store(chosen, _g(rt, "block"))
    next_, end = _arena(rt)
    space = e.at(chosen, 16, ir.IntType(8))
    start = e.b.sub(e.b.and_(e.b.add(e.b.ptrtoint(space, I64), e.c(HEADER + 31)), e.c(-32)), e.c(HEADER))
    e.b.store(e.b.inttoptr(start, PTR), next_)
    e.b.store(e.at(space, BLOCK, ir.IntType(8)), end)
    e.ret()


@_helper("alk_scope_large", VOID, PTR)
def _scope_large(rt: Runtime, fn: ir.Function) -> None:
    """Note a big piece handed out for the request, to give it back with the request."""
    e = Emit(rt, fn)
    count, room = e.b.load(_g(rt, "large_count"), typ=I64), e.b.load(_g(rt, "large_room"), typ=I64)
    with e.when(e.b.icmp_signed(">=", count, room)):
        bigger = e.b.select(e.b.icmp_signed("==", room, e.c(0)), e.c(16), e.b.mul(room, e.c(2)))
        moved = _c(e, "realloc", PTR, [PTR, I64], e.b.load(_g(rt, "large"), typ=PTR), e.b.mul(bigger, e.c(8)))
        e.b.store(moved, _g(rt, "large"))
        e.b.store(bigger, _g(rt, "large_room"))
    e.b.store(fn.args[0], e.at(e.b.load(_g(rt, "large"), typ=PTR), count, PTR))
    e.b.store(e.b.add(count, e.c(1)), _g(rt, "large_count"))
    e.ret()


@_helper("alk_scope_begin", BOOL)
def _scope_begin(rt: Runtime, fn: ir.Function) -> None:
    """A request starts: from now on, memory comes from the request's blocks, from the first."""
    e = Emit(rt, fn)
    next_, end = _arena(rt)
    with e.when(e.b.icmp_signed("==", e.b.load(_g(rt, "on"), typ=I64), e.c(0))):
        e.b.store(e.b.load(next_, typ=PTR), _g(rt, "kept_next"))
        e.b.store(e.b.load(end, typ=PTR), _g(rt, "kept_end"))
    e.b.store(e.c(1), _g(rt, "on"))
    e.b.store(e.c(0), _g(rt, "paused"))
    e.b.store(ir.Constant(PTR, None), _g(rt, "block"))
    e.helper("alk_scope_more")
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_scope_end", BOOL)
def _scope_end(rt: Runtime, fn: ir.Function) -> None:
    """A request is answered: memory comes from the program's own blocks again, and the request's big pieces are
    given back (its blocks are kept for the next request). Also after a mistake, wherever it happened."""
    e = Emit(rt, fn)
    next_, end = _arena(rt)
    on, paused = e.b.load(_g(rt, "on"), typ=I64), e.b.load(_g(rt, "paused"), typ=I64)
    with e.when(e.b.icmp_signed("!=", e.b.or_(on, paused), e.c(0))):
        with e.when(e.b.icmp_signed("==", paused, e.c(0))):  # (paused: the program's own blocks are in use already)
            e.b.store(e.b.load(_g(rt, "kept_next"), typ=PTR), next_)
            e.b.store(e.b.load(_g(rt, "kept_end"), typ=PTR), end)
        large = e.b.load(_g(rt, "large"), typ=PTR)
        with e.counting(0, e.b.load(_g(rt, "large_count"), typ=I64)) as i:
            _c(e, "free", VOID, [PTR], e.b.load(e.at(large, i, PTR), typ=PTR))
        e.b.store(e.c(0), _g(rt, "large_count"))
        e.b.store(e.c(0), _g(rt, "on"))
        e.b.store(e.c(0), _g(rt, "paused"))
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_scope_pause", BOOL)
def _scope_pause(rt: Runtime, fn: ir.Function) -> None:
    """Set the request's blocks aside: memory comes from the program's own (for what outlives the request)."""
    e = Emit(rt, fn)
    next_, end = _arena(rt)
    paused = e.b.load(_g(rt, "paused"), typ=I64)
    with e.when(e.b.and_(e.b.icmp_signed("==", paused, e.c(0)),
                         e.b.icmp_signed("!=", e.b.load(_g(rt, "on"), typ=I64), e.c(0)))):
        e.b.store(e.b.load(next_, typ=PTR), _g(rt, "own_next"))
        e.b.store(e.b.load(end, typ=PTR), _g(rt, "own_end"))
        e.b.store(e.b.load(_g(rt, "kept_next"), typ=PTR), next_)
        e.b.store(e.b.load(_g(rt, "kept_end"), typ=PTR), end)
        e.b.store(e.c(0), _g(rt, "on"))
        e.b.store(e.c(1), _g(rt, "paused"))
        e.ret(ir.Constant(BOOL, 1))
    with e.when(e.b.icmp_signed("!=", paused, e.c(0))):
        e.b.store(e.b.add(paused, e.c(1)), _g(rt, "paused"))
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_scope_resume", BOOL)
def _scope_resume(rt: Runtime, fn: ir.Function) -> None:
    """Back to the request's blocks."""
    e = Emit(rt, fn)
    next_, end = _arena(rt)
    paused = e.b.load(_g(rt, "paused"), typ=I64)
    with e.when(e.b.icmp_signed("==", paused, e.c(1))):
        e.b.store(e.b.load(next_, typ=PTR), _g(rt, "kept_next"))
        e.b.store(e.b.load(end, typ=PTR), _g(rt, "kept_end"))
        e.b.store(e.b.load(_g(rt, "own_next"), typ=PTR), next_)
        e.b.store(e.b.load(_g(rt, "own_end"), typ=PTR), end)
        e.b.store(e.c(1), _g(rt, "on"))
    with e.when(e.b.icmp_signed(">", paused, e.c(0))):
        e.b.store(e.b.sub(paused, e.c(1)), _g(rt, "paused"))
    e.ret(ir.Constant(BOOL, 1))


def _text_back(symbol: str, params: list):
    """A helper calling the bridge's `symbol`, which gives text: the program's own copy of it."""
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        given = b.call(rt.c_function(symbol, PTR, params), list(fn.args))
        b.ret(b.call(rt.helper("alk_strdup"), [given]))
    return body


def _register() -> None:
    nothing = [
        ("serve", [I64, PTR, I64]), ("route", [PTR, PTR, PTR]), ("run", []), ("reply", [PTR, I64, I64]),
        ("go_to", [PTR]), ("reply_file", [PTR]), ("page_begin", []), ("page_text", [PTR]), ("page_value", [PTR]),
        ("page_end", [I64]), ("stop", []),
    ]
    for tool, params in nothing:
        symbol = "alkw_stop_website" if tool == "stop" else f"alkw_{tool}"
        _helper(f"alk_web_{tool}", BOOL, *params)(_calling(symbol, BOOL, params, True))
    _helper("alk_web_form", PTR, PTR)(_text_back("alkw_form_field", [PTR]))
    _helper("alk_web_request", PTR, I64)(_text_back("alkw_request_field", [I64]))


@_helper("alk_web_flush", BOOL)
def _flush(rt: Runtime, fn: ir.Function) -> None:
    """What a request's steps showed is written out when the request is answered (a website's log, as it goes)."""
    b = ir.IRBuilder(fn.append_basic_block())
    b.call(rt.helper("alk_out_flush"), [])
    b.ret(ir.Constant(BOOL, 1))


@_helper("alk_web_begin", BOOL, PTR)
def _begin(rt: Runtime, fn: ir.Function) -> None:
    """The program's own stop, its folder, and how to end a request's memory after a mistake in its steps."""
    b = ir.IRBuilder(fn.append_basic_block())
    begin = rt.c_function("alkw_begin", VOID, [PTR, PTR, PTR])
    b.call(begin, [rt.helper("alk_stop"), fn.args[0], rt.helper("alk_scope_end")])
    b.ret(ir.Constant(BOOL, 1))


_register()

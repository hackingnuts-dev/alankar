"""Runtime: a program's windows as a page ('alankar build for web'), and getting pages from there.

Each alk_page_... helper is the page's own alkp_... function (alankar/bridges/page/page_web.js), which the
WebAssembly program imports: the same steps as alk_ui_... for Windows (alankar/runtime/ui.py), on the page's
elements instead of Windows' controls. Waiting for the next click (alkp_next_event) and getting a page
(alkp_fetch) pause the program until the browser has an answer (JSPI), so the page goes on meanwhile.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit
from .games import _calling
from .helpers import F64, I32, I64, PTR, Runtime, _helper

# Each helper: (what it gives back, what it is given), as alk_ui_... has them
FORWARDED = {
    "window": (BOOL, [I64, PTR, I64, I64]),
    "add": (BOOL, [I64, I64, I64, I64, PTR]),
    "menu": (BOOL, [I64, I64, PTR]),
    "menu_item": (BOOL, [I64, I64, PTR]),
    "show": (BOOL, []),
    "next_event": (I64, []),
    "is_button": (BOOL, [I64]),
    "text": (PTR, [I64]),
    "set_text": (BOOL, [I64, PTR]),
    "list_add": (BOOL, [I64, PTR, I64]),
    "choice": (PTR, [I64]),
    "clear": (BOOL, [I64]),
    "close": (BOOL, [I64]),
    "scroll": (F64, [I64]),
    "set_offset": (BOOL, [I64, F64]),
    "offset": (F64, [I64]),
}


def _register() -> None:
    for tool, (returns, params) in FORWARDED.items():
        _helper(f"alk_page_{tool}", returns, *params)(_calling(f"alkp_{tool}", returns, params, False))


_register()


@_helper("alk_page_items", PTR, I64)
def _items(rt: Runtime, fn: ir.Function) -> None:
    """Every item of a list, as a list of text."""
    e = Emit(rt, fn)
    [number] = fn.args
    count = e.b.call(rt.c_function("alkp_item_count", I64, [I64]), [number])
    made = e.helper("alk_list_new", count)
    item = rt.c_function("alkp_item", PTR, [I64, I64])
    with e.counting(0, count) as at:
        e.helper("alk_list_push", made, e.b.ptrtoint(e.b.call(item, [number, at]), I64))
    e.ret(made)


def get_page_in_a_page(rt: Runtime, fn: ir.Function) -> None:
    """'get the page at ...' in a page: the browser's fetch (relative addresses are from the page's own). No
    answer, or an error answer: fail, as on Windows."""
    e = Emit(rt, fn)
    failed = e.var(I32, 0)
    got = e.b.call(rt.c_function("alkp_fetch", PTR, [PTR, PTR]), [fn.args[0], failed])
    with e.when(e.b.icmp_signed("!=", e.get(failed), e.c(0, I32))):
        e.fail(got)
        e.ret(e.text(""))
    e.ret(got)


# --- the same, in a Windows window: a window there doesn't scroll, and an offset moves nothing ----------------

@_helper("alk_ui_scroll", F64, I64)
def _scroll(rt: Runtime, fn: ir.Function) -> None:
    ir.IRBuilder(fn.append_basic_block()).ret(ir.Constant(F64, 0.0))


def _offsets(rt: Runtime) -> ir.GlobalVariable:
    from .ui import MOST
    return rt.global_value("alk.ui.offset", ir.ArrayType(F64, MOST))


@_helper("alk_ui_set_offset", BOOL, I64, F64)
def _set_offset(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    at = b.gep(_offsets(rt), [ir.Constant(I32, 0), fn.args[0]])
    b.store(fn.args[1], at)
    b.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_offset", F64, I64)
def _offset(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(b.gep(_offsets(rt), [ir.Constant(I32, 0), fn.args[0]]), typ=F64))

"""Runtime: a program's windows built for Linux, on GTK 4 (alankar/bridges/linux/gtk_ui.c).

Each alk_gtk_... helper is gtk_ui.c's alkgtk_... function: the same steps as alk_ui_... for Windows
(alankar/runtime/ui.py), on GTK's widgets instead of Windows' controls.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit
from .games import _calling
from .helpers import F64, I64, PTR, Runtime, _helper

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
}


def _same_as_windows(name: str, returns, params):
    """Scrolling and offsets: a window doesn't scroll, and an offset moves nothing (as on Windows)."""
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        b.ret(b.call(rt.helper(f"alk_ui_{name}"), list(fn.args)))
    _helper(f"alk_gtk_{name}", returns, *params)(body)


def _register() -> None:
    for tool, (returns, params) in FORWARDED.items():
        _helper(f"alk_gtk_{tool}", returns, *params)(_calling(f"alkgtk_{tool}", returns, params, False))
    _same_as_windows("scroll", F64, [I64])
    _same_as_windows("set_offset", BOOL, [I64, F64])
    _same_as_windows("offset", F64, [I64])


_register()


@_helper("alk_gtk_items", PTR, I64)
def _items(rt: Runtime, fn: ir.Function) -> None:
    """Every item of a list, as a list of text."""
    e = Emit(rt, fn)
    [number] = fn.args
    count = e.b.call(rt.c_function("alkgtk_item_count", I64, [I64]), [number])
    made = e.helper("alk_list_new", count)
    item = rt.c_function("alkgtk_item", PTR, [I64, I64])
    with e.counting(0, count) as at:
        e.helper("alk_list_push", made, e.b.ptrtoint(e.b.call(item, [number, at]), I64))
    e.ret(made)

"""Runtime: windows, and the buttons, text boxes, labels, lists and menus in them (the screens and buttons pillar).

Built on Windows' own controls (user32 and comctl32, with the modern look turned on by a manifest the linker puts
in the program), called directly: nothing to install or ship, a few kilobytes in the program, and controls that
look and behave as every other Windows program's do (Tab moves between them, they follow the screen's scaling).

The program keeps a table of its windows and controls, by the number the Checker gave each (see
alankar/checker/windows.py): its Windows handle, what it is, the window it is in, and its row there. Each window
lays its controls out in rows, top to bottom, stretched across the window: lists (or, if there are none, rows
of buttons) take the height left over, so the layout holds when the window is made bigger or smaller.

A click doesn't run any steps by itself: the window's procedure posts the number of the control clicked back
to the window, and alk_ui_next_event hands it to the program, whose own loop runs the steps for it (see
alankar/translator/windows.py). So the steps run in the program itself, never inside Windows' own code.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit
from .helpers import I32, I64, I8, PTR, VOID, Runtime, _helper
from .more import _utf8, _wide

MOST = 4001  # table entries: the Checker allows at most 4000 windows and controls (numbered from 1)
# What each entry is (alk.ui.kind)
BUTTON, TEXT_BOX, LABEL, LIST, WINDOW, MENU, MENU_ITEM = 1, 2, 3, 4, 5, 6, 7
I16 = ir.IntType(16)

# Windows' numbers
WS_OVERLAPPEDWINDOW, WS_CLIPCHILDREN, WS_CHILD, WS_VISIBLE, WS_TABSTOP = 0x00CF0000, 0x02000000, 0x40000000, \
    0x10000000, 0x00010000
WS_VSCROLL, WS_EX_CLIENTEDGE, ES_AUTOHSCROLL, SS_CENTERIMAGE, LBS_NOTIFY, LBS_NOINTEGRALHEIGHT = \
    0x00200000, 0x200, 0x80, 0x200, 0x1, 0x100
CW_USEDEFAULT = -0x80000000
WM_DESTROY, WM_SIZE, WM_CLOSE, WM_SETFONT, WM_COMMAND, WM_CTLCOLORSTATIC, WM_DPICHANGED, WM_APP = \
    0x2, 0x5, 0x10, 0x30, 0x111, 0x138, 0x2E0, 0x8000
WM_GETMINMAXINFO = 0x24
EN_CHANGE, LBN_SELCHANGE = 0x300, 1
LB_ADDSTRING, LB_INSERTSTRING, LB_RESETCONTENT, LB_GETCURSEL, LB_GETTEXT, LB_GETTEXTLEN, LB_GETCOUNT = \
    0x180, 0x181, 0x184, 0x188, 0x189, 0x18A, 0x18B
COLOR_WINDOW, SW_SHOW, SWP_NOZORDER, SWP_NOACTIVATE, SWP_NOMOVE = 5, 5, 0x4, 0x10, 0x2
MF_STRING, MF_POPUP = 0x0, 0x10
SPI_GETNONCLIENTMETRICS, NONCLIENTMETRICS_SIZE, MESSAGE_FONT_AT = 0x29, 504, 408
# Sizes, in points (a point is a pixel on a screen at 100% scaling): the space around and between controls, and
# the height of each kind of row. A list (or, without one, a row of buttons) takes the height left over.
MARGIN, GAP = 12, 8
HEIGHT = {BUTTON: 34, TEXT_BOX: 30, LABEL: 24, LIST: 120}  # (a list: as it starts; it can shrink to SMALLEST_LIST)
SMALLEST_LIST, SMALLEST_WIDTH = 48, 160
DEFAULT_WIDTH = 340


# --- the table --------------------------------------------------------------------------------------------------

def _table(rt: Runtime, what: str) -> ir.GlobalVariable:
    """One column of the table: alk.ui.handle, kind, window, row, text (menus), font (windows), ..."""
    table = rt.global_value(f"alk.ui.{what}", ir.ArrayType(I64, MOST))
    table.type = PTR  # (seen from outside, just where it starts)
    return table


def _get(e: Emit, what: str, number: ir.Value) -> ir.Value:
    return e.load(_table(e.rt, what), number)


def _put(e: Emit, what: str, number: ir.Value, value) -> None:
    e.store(value, _table(e.rt, what), number)


def _handle(e: Emit, number: ir.Value) -> ir.Value:
    return e.b.inttoptr(_get(e, "handle", number), PTR)


def _count(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.ui.count", I64)  # the highest number in the table


def _user32(e: Emit, name: str, returns, params, *args):
    return e.b.call(e.rt.c_function(name, returns, params), list(args))


def _send(e: Emit, handle: ir.Value, message: int, wparam, lparam) -> ir.Value:
    wparam = wparam if isinstance(wparam, ir.Value) else e.c(wparam)
    lparam = lparam if isinstance(lparam, ir.Value) else e.c(lparam)
    return _user32(e, "SendMessageW", I64, [PTR, I32, I64, I64], handle, e.c(message, I32), wparam, lparam)


def _wide_constant(rt: Runtime, value: str) -> ir.GlobalVariable:
    """Constant UTF-16 text (a class name such as BUTTON), as Windows' W functions want it."""
    name = f"alk.ui.w.{value}"
    if name in rt.module.globals:
        return rt.module.globals[name]
    data = [ord(c) for c in value] + [0]
    kind = ir.ArrayType(I16, len(data))
    gv = ir.GlobalVariable(rt.module, kind, name=name)
    gv.global_constant, gv.linkage, gv.initializer = True, "private", ir.Constant(kind, data)
    gv.type = PTR
    return gv


def _at(e: Emit, memory: ir.Value, offset: int) -> ir.Value:
    """The address `offset` bytes into a piece of memory (a field of one of Windows' structures)."""
    return e.b.gep(memory, [e.c(offset)], source_etype=I8)


def _scaled(e: Emit, points, dpi: ir.Value) -> ir.Value:
    """Points to pixels on this screen (96 dots per inch is 100%)."""
    points = points if isinstance(points, ir.Value) else e.c(points)
    return e.b.sdiv(e.b.mul(points, dpi), e.c(96))


def _dpi(e: Emit, window: ir.Value) -> ir.Value:
    dpi = e.b.zext(_user32(e, "GetDpiForWindow", I32, [PTR], window), I64)
    return e.b.select(e.b.icmp_signed("==", dpi, e.c(0)), e.c(96), dpi)


def _window_of(e: Emit, handle: ir.Value) -> ir.Value:
    """The number of the window with this handle (0 if none)."""
    found = e.var(I64, 0)
    wanted = e.b.ptrtoint(handle, I64)
    with e.counting(1, e.b.add(e.b.load(_count(e.rt), typ=I64), e.c(1))) as number:
        same = e.b.and_(e.b.icmp_signed("==", _get(e, "handle", number), wanted),
                        e.b.icmp_signed("==", _get(e, "kind", number), e.c(WINDOW)))
        with e.when(same):
            e.set(found, number)
    return e.get(found)


# --- making windows and controls ----------------------------------------------------------------------------------

@_helper("alk_ui_start", VOID)
def _start(rt: Runtime, fn: ir.Function) -> None:
    """Once: sharp text on scaled screens, the modern controls, and the kind of window Alankar's windows are."""
    e = Emit(rt, fn)
    started = rt.global_value("alk.ui.started", I64)
    with e.when(e.b.icmp_signed("==", e.b.load(started, typ=I64), e.c(0))):
        e.b.store(e.c(1), started)
        # Each screen's own scaling (per monitor, version 2): Windows doesn't stretch the window's pixels, so
        # text stays sharp; the layout scales itself instead (see _layout).
        _user32(e, "SetProcessDpiAwarenessContext", I32, [PTR], e.b.inttoptr(e.c(-4), PTR))
        controls = e.malloc(8)
        e.store(e.c(8, I32), controls, 0, I32)
        e.store(e.c(0x40FF, I32), controls, 1, I32)  # the standard classes, and the common ones
        _user32(e, "InitCommonControlsEx", I32, [PTR], controls)
        kind = e.malloc(80)  # WNDCLASSEXW
        _user32(e, "memset", PTR, [PTR, I32, I64], kind, e.c(0, I32), e.c(80))
        e.b.store(e.c(80, I32), _at(e, kind, 0))
        e.b.store(e.c(3, I32), _at(e, kind, 4))  # redrawn when the size changes
        e.b.store(rt.helper("alk_ui_proc"), _at(e, kind, 8))
        instance = _user32(e, "GetModuleHandleW", PTR, [PTR], ir.Constant(PTR, None))
        e.b.store(instance, _at(e, kind, 24))
        arrow = _user32(e, "LoadCursorW", PTR, [PTR, PTR], ir.Constant(PTR, None), e.b.inttoptr(e.c(32512), PTR))
        e.b.store(arrow, _at(e, kind, 40))
        e.b.store(e.b.inttoptr(e.c(COLOR_WINDOW + 1), PTR), _at(e, kind, 48))
        e.b.store(_wide_constant(rt, "AlankarWindow"), _at(e, kind, 64))
        _user32(e, "RegisterClassExW", I16, [PTR], kind)
    e.ret()


def _font(e: Emit, window: ir.Value, dpi: ir.Value) -> ir.Value:
    """The font Windows uses for messages (Segoe UI), at this screen's scaling."""
    metrics = e.malloc(NONCLIENTMETRICS_SIZE)
    _user32(e, "memset", PTR, [PTR, I32, I64], metrics, e.c(0, I32), e.c(NONCLIENTMETRICS_SIZE))
    e.b.store(e.c(NONCLIENTMETRICS_SIZE, I32), metrics)
    _user32(e, "SystemParametersInfoForDpi", I32, [I32, I32, PTR, I32, I32], e.c(SPI_GETNONCLIENTMETRICS, I32),
            e.c(NONCLIENTMETRICS_SIZE, I32), metrics, e.c(0, I32), e.b.trunc(dpi, I32))
    return _user32(e, "CreateFontIndirectW", PTR, [PTR], _at(e, metrics, MESSAGE_FONT_AT))


def _use_font(e: Emit, window: ir.Value) -> None:
    """Make the window's font for its screen's scaling (again, if the scaling changed), and give it to each of
    its controls."""
    handle = _handle(e, window)
    dpi = _dpi(e, handle)
    with e.when(e.b.icmp_signed("!=", _get(e, "dpi", window), dpi)):
        _put(e, "dpi", window, dpi)
        _put(e, "font", window, e.b.ptrtoint(_font(e, handle, dpi), I64))
        with e.counting(1, e.b.add(e.b.load(_count(e.rt), typ=I64), e.c(1))) as number:
            mine = e.b.and_(e.b.icmp_signed("==", _get(e, "window", number), window),
                            e.b.icmp_signed("<=", _get(e, "kind", number), e.c(LIST)))
            with e.when(mine):
                _send(e, _handle(e, number), WM_SETFONT, _get(e, "font", window), 1)


@_helper("alk_ui_window", BOOL, I64, PTR, I64, I64)
def _window(rt: Runtime, fn: ir.Function) -> None:
    """Make window `number` (not shown yet), with this title, and this size inside in points (0: as it needs)."""
    e = Emit(rt, fn)
    number, title, width, height = fn.args
    e.helper("alk_ui_start")
    style = e.c(WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, I32)
    anywhere = e.c(CW_USEDEFAULT, I32)
    instance = _user32(e, "GetModuleHandleW", PTR, [PTR], ir.Constant(PTR, None))
    null = ir.Constant(PTR, None)
    handle = _user32(e, "CreateWindowExW", PTR, [I32, PTR, PTR, I32, I32, I32, I32, I32, PTR, PTR, PTR, PTR],
                     e.c(0, I32), _wide_constant(rt, "AlankarWindow"), _wide(e, title), style, anywhere, anywhere,
                     anywhere, anywhere, null, null, instance, null)
    with e.when(e.b.icmp_unsigned("==", handle, null)):
        e.stop(e.text("Windows couldn't make a window."))
    _put(e, "handle", number, e.b.ptrtoint(handle, I64))
    _put(e, "kind", number, e.c(WINDOW))
    _put(e, "width", number, width)
    _put(e, "height", number, height)
    count = _count(rt)
    e.b.store(e.b.select(e.b.icmp_signed(">", number, e.b.load(count, typ=I64)), number, e.b.load(count, typ=I64)),
              count)
    _use_font(e, number)
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_add", BOOL, I64, I64, I64, I64, PTR)
def _add(rt: Runtime, fn: ir.Function) -> None:
    """Add control `number` (a button, text box, label or list) to a window, on a row, showing this text."""
    e = Emit(rt, fn)
    number, kind, window, row, text = fn.args
    parent = _handle(e, window)
    styles = {BUTTON: ("BUTTON", WS_TABSTOP, 0), TEXT_BOX: ("EDIT", WS_TABSTOP | ES_AUTOHSCROLL, WS_EX_CLIENTEDGE),
              LABEL: ("STATIC", SS_CENTERIMAGE, 0),
              LIST: ("LISTBOX", WS_TABSTOP | WS_VSCROLL | LBS_NOTIFY | LBS_NOINTEGRALHEIGHT, WS_EX_CLIENTEDGE)}
    made = e.var(PTR, ir.Constant(PTR, None))
    instance = _user32(e, "GetModuleHandleW", PTR, [PTR], ir.Constant(PTR, None))
    shown = _wide(e, text)
    for code, (class_name, style, extended) in styles.items():
        with e.when(e.b.icmp_signed("==", kind, e.c(code))):
            e.set(made, _user32(e, "CreateWindowExW", PTR,
                                [I32, PTR, PTR, I32, I32, I32, I32, I32, PTR, PTR, PTR, PTR],
                                e.c(extended, I32), _wide_constant(rt, class_name), shown,
                                e.c(WS_CHILD | WS_VISIBLE | style, I32), e.c(0, I32), e.c(0, I32), e.c(0, I32),
                                e.c(0, I32), parent, e.b.inttoptr(number, PTR), instance, ir.Constant(PTR, None)))
    with e.when(e.b.icmp_unsigned("==", e.get(made), ir.Constant(PTR, None))):
        e.stop(e.text("Windows couldn't make a control."))
    _put(e, "handle", number, e.b.ptrtoint(e.get(made), I64))
    _put(e, "kind", number, kind)
    _put(e, "window", number, window)
    _put(e, "row", number, row)
    count = _count(rt)
    e.b.store(e.b.select(e.b.icmp_signed(">", number, e.b.load(count, typ=I64)), number, e.b.load(count, typ=I64)),
              count)
    _send(e, e.get(made), WM_SETFONT, _get(e, "font", window), 1)
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_menu", BOOL, I64, I64, PTR)
def _menu(rt: Runtime, fn: ir.Function) -> None:
    """Menu `number` at the top of a window (the window gets a menu bar for its first one)."""
    e = Emit(rt, fn)
    number, window, text = fn.args
    handle = _handle(e, window)
    bar = e.var(PTR, _user32(e, "GetMenu", PTR, [PTR], handle))
    with e.when(e.b.icmp_unsigned("==", e.get(bar), ir.Constant(PTR, None))):
        e.set(bar, _user32(e, "CreateMenu", PTR, []))
        _user32(e, "SetMenu", I32, [PTR, PTR], handle, e.get(bar))
    popup = _user32(e, "CreatePopupMenu", PTR, [])
    _user32(e, "AppendMenuW", I32, [PTR, I32, I64, PTR], e.get(bar), e.c(MF_POPUP, I32), e.b.ptrtoint(popup, I64),
            _wide(e, text))
    _user32(e, "DrawMenuBar", I32, [PTR], handle)
    _put(e, "handle", number, e.b.ptrtoint(popup, I64))
    _put(e, "kind", number, e.c(MENU))
    _put(e, "window", number, window)
    _put(e, "text", number, e.b.ptrtoint(text, I64))
    count = _count(rt)
    e.b.store(e.b.select(e.b.icmp_signed(">", number, e.b.load(count, typ=I64)), number, e.b.load(count, typ=I64)),
              count)
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_menu_item", BOOL, I64, I64, PTR)
def _menu_item(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    number, menu, text = fn.args
    _user32(e, "AppendMenuW", I32, [PTR, I32, I64, PTR], _handle(e, menu), e.c(MF_STRING, I32), number, _wide(e, text))
    _put(e, "kind", number, e.c(MENU_ITEM))
    _put(e, "window", number, _get(e, "window", menu))
    _put(e, "text", number, e.b.ptrtoint(text, I64))
    count = _count(rt)
    e.b.store(e.b.select(e.b.icmp_signed(">", number, e.b.load(count, typ=I64)), number, e.b.load(count, typ=I64)),
              count)
    e.ret(ir.Constant(BOOL, 1))


# --- laying out ---------------------------------------------------------------------------------------------------

@_helper("alk_ui_layout", VOID, I64)
def _layout(rt: Runtime, fn: ir.Function) -> None:
    """Put a window's controls in their rows: each row as wide as the window (its controls sharing it equally),
    each as tall as its kind of control needs; the height left over goes to the rows with a list, or if there
    are none, to the rows of buttons."""
    e = Emit(rt, fn)
    [window] = fn.args
    handle = _handle(e, window)
    _use_font(e, window)
    dpi = _get(e, "dpi", window)
    rect = e.malloc(16)
    _user32(e, "GetClientRect", I32, [PTR, PTR], handle, rect)
    width, height = e.b.sext(e.load(rect, 2, I32), I64), e.b.sext(e.load(rect, 3, I32), I64)
    margin, gap = _scaled(e, MARGIN, dpi), _scaled(e, GAP, dpi)
    last = e.b.add(e.b.load(_count(rt), typ=I64), e.c(1))
    rows = e.var(I64, 0)  # how many rows the window has
    with e.counting(1, last) as number:
        mine = e.b.and_(e.b.icmp_signed("==", _get(e, "window", number), window),
                        e.b.icmp_signed("<=", _get(e, "kind", number), e.c(LIST)))
        with e.when(mine):
            e.set(rows, e.b.select(e.b.icmp_signed(">", e.b.add(_get(e, "row", number), e.c(1)), e.get(rows)),
                                   e.b.add(_get(e, "row", number), e.c(1)), e.get(rows)))
    count = e.get(rows)
    tall = e.malloc(e.b.mul(e.b.add(count, e.c(1)), e.c(8)))      # each row's height
    across = e.malloc(e.b.mul(e.b.add(count, e.c(1)), e.c(8)))    # how many controls it has
    growing = e.malloc(e.b.mul(e.b.add(count, e.c(1)), e.c(8)))   # 2: it has a list; 1: only buttons; 0: neither
    with e.counting(0, count) as row:
        e.store(0, tall, row)
        e.store(0, across, row)
        e.store(1, growing, row)
    with e.counting(1, last) as number:
        mine = e.b.and_(e.b.icmp_signed("==", _get(e, "window", number), window),
                        e.b.icmp_signed("<=", _get(e, "kind", number), e.c(LIST)))
        with e.when(mine):
            row, kind = _get(e, "row", number), _get(e, "kind", number)
            needs = _needs(e, kind, SMALLEST_LIST)
            needs = _scaled(e, needs, dpi)
            e.store(e.b.select(e.b.icmp_signed(">", needs, e.load(tall, row)), needs, e.load(tall, row)), tall, row)
            e.store(e.b.add(e.load(across, row), e.c(1)), across, row)
            grows = e.b.select(e.b.icmp_signed("==", kind, e.c(LIST)), e.c(2),
                               e.b.select(e.b.icmp_signed("==", kind, e.c(BUTTON)), e.load(growing, row), e.c(0)))
            e.store(e.b.select(e.b.icmp_signed("==", e.load(growing, row), e.c(2)), e.c(2), grows), growing, row)
    # Which rows grow: those with a list, if any; otherwise the rows of buttons.
    used, lists, buttons = e.var(I64, 0), e.var(I64, 0), e.var(I64, 0)
    with e.counting(0, count) as row:
        e.add_to(used, e.load(tall, row))
        with e.when(e.b.icmp_signed("==", e.load(growing, row), e.c(2))):
            e.add_to(lists, 1)
        with e.when(e.b.icmp_signed("==", e.load(growing, row), e.c(1))):
            e.add_to(buttons, 1)
    grow_kind = e.b.select(e.b.icmp_signed(">", e.get(lists), e.c(0)), e.c(2), e.c(1))
    growers = e.b.select(e.b.icmp_signed(">", e.get(lists), e.c(0)), e.get(lists), e.get(buttons))
    spare = e.b.sub(e.b.sub(height, e.b.mul(margin, e.c(2))), e.get(used))
    spare = e.b.sub(spare, e.b.mul(gap, e.b.sub(count, e.c(1))))
    spare = e.b.select(e.b.icmp_signed("<", spare, e.c(0)), e.c(0), spare)
    each = e.b.select(e.b.icmp_signed(">", growers, e.c(0)), e.b.sdiv(spare, e.b.select(
        e.b.icmp_signed(">", growers, e.c(0)), growers, e.c(1))), e.c(0))
    with e.counting(0, count) as row:
        with e.when(e.b.icmp_signed("==", e.load(growing, row), grow_kind)):
            e.store(e.b.add(e.load(tall, row), each), tall, row)
    # Where each row starts (from the top), then each control in it.
    tops = e.malloc(e.b.mul(e.b.add(count, e.c(1)), e.c(8)))
    y = e.var(I64, margin)
    with e.counting(0, count) as row:
        e.store(e.get(y), tops, row)
        e.add_to(y, e.b.add(e.load(tall, row), gap))
    placed = e.malloc(e.b.mul(e.b.add(count, e.c(1)), e.c(8)))  # how many of each row's controls are placed
    with e.counting(0, count) as row:
        e.store(0, placed, row)
    inside = e.b.sub(width, e.b.mul(margin, e.c(2)))
    with e.counting(1, last) as number:
        mine = e.b.and_(e.b.icmp_signed("==", _get(e, "window", number), window),
                        e.b.icmp_signed("<=", _get(e, "kind", number), e.c(LIST)))
        with e.when(mine):
            row = _get(e, "row", number)
            n, k = e.load(across, row), e.load(placed, row)
            room = e.b.sub(inside, e.b.mul(gap, e.b.sub(n, e.c(1))))
            left = e.b.add(margin, e.b.add(e.b.sdiv(e.b.mul(room, k), n), e.b.mul(gap, k)))
            right = e.b.add(margin, e.b.add(e.b.sdiv(e.b.mul(room, e.b.add(k, e.c(1))), n), e.b.mul(gap, k)))
            e.store(e.b.add(k, e.c(1)), placed, row)
            _user32(e, "MoveWindow", I32, [PTR, I32, I32, I32, I32, I32], _handle(e, number),
                    e.b.trunc(left, I32), e.b.trunc(e.load(tops, row), I32), e.b.trunc(e.b.sub(right, left), I32),
                    e.b.trunc(e.load(tall, row), I32), e.c(1, I32))
    e.ret()


def _needs(e: Emit, kind: ir.Value, list_height: int) -> ir.Value:
    """How tall a control of this kind is, in points."""
    needs = e.c(HEIGHT[BUTTON])
    for code in (TEXT_BOX, LABEL, LIST):
        needs = e.b.select(e.b.icmp_signed("==", kind, e.c(code)),
                           e.c(list_height if code == LIST else HEIGHT[code]), needs)
    return needs


def _natural_height(e: Emit, window: ir.Value, list_height: int = HEIGHT[LIST]) -> ir.Value:
    """How tall a window's inside needs to be, in points, for its rows at their own heights (lists this tall)."""
    last = e.b.add(e.b.load(_count(e.rt), typ=I64), e.c(1))
    rows = e.var(I64, 0)
    total = e.var(I64, 0)
    # (rows are numbered in order, so a row's height is the tallest control on it: add each row once, at its
    # tallest control, by going through the rows)
    tallest = e.malloc(e.b.mul(last, e.c(8)))
    with e.counting(0, last) as row:
        e.store(0, tallest, row)
    with e.counting(1, last) as number:
        mine = e.b.and_(e.b.icmp_signed("==", _get(e, "window", number), window),
                        e.b.icmp_signed("<=", _get(e, "kind", number), e.c(LIST)))
        with e.when(mine):
            row, kind = _get(e, "row", number), _get(e, "kind", number)
            needs = _needs(e, kind, list_height)
            e.store(e.b.select(e.b.icmp_signed(">", needs, e.load(tallest, row)), needs, e.load(tallest, row)),
                    tallest, row)
            e.set(rows, e.b.select(e.b.icmp_signed(">", e.b.add(row, e.c(1)), e.get(rows)), e.b.add(row, e.c(1)),
                                   e.get(rows)))
    with e.counting(0, e.get(rows)) as row:
        e.add_to(total, e.load(tallest, row))
    gaps = e.b.mul(e.c(GAP), e.b.select(e.b.icmp_signed(">", e.get(rows), e.c(0)), e.b.sub(e.get(rows), e.c(1)),
                                        e.c(0)))
    return e.b.add(e.b.add(e.get(total), gaps), e.c(2 * MARGIN))


@_helper("alk_ui_show", BOOL)
def _show(rt: Runtime, fn: ir.Function) -> None:
    """Once the program's other steps are done: give each window its size, lay it out and show it."""
    e = Emit(rt, fn)
    windows = rt.global_value("alk.ui.open", I64)
    with e.counting(1, e.b.add(e.b.load(_count(rt), typ=I64), e.c(1))) as number:
        with e.when(e.b.icmp_signed("==", _get(e, "kind", number), e.c(WINDOW))):
            handle = _handle(e, number)
            dpi = _dpi(e, handle)
            width, height = _get(e, "width", number), _get(e, "height", number)
            width = e.b.select(e.b.icmp_signed("==", width, e.c(0)), e.c(DEFAULT_WIDTH), width)
            height = e.b.select(e.b.icmp_signed("==", height, e.c(0)), _natural_height(e, number), height)
            rect = e.malloc(16)
            e.store(e.c(0, I32), rect, 0, I32)
            e.store(e.c(0, I32), rect, 1, I32)
            e.store(e.b.trunc(_scaled(e, width, dpi), I32), rect, 2, I32)
            e.store(e.b.trunc(_scaled(e, height, dpi), I32), rect, 3, I32)
            has_menu = e.b.zext(e.b.icmp_unsigned("!=", _user32(e, "GetMenu", PTR, [PTR], handle),
                                                  ir.Constant(PTR, None)), I32)
            _user32(e, "AdjustWindowRectExForDpi", I32, [PTR, I32, I32, I32, I32], rect,
                    e.c(WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, I32), has_menu, e.c(0, I32), e.b.trunc(dpi, I32))
            outer_width = e.b.sub(e.load(rect, 2, I32), e.load(rect, 0, I32))
            outer_height = e.b.sub(e.load(rect, 3, I32), e.load(rect, 1, I32))
            _user32(e, "SetWindowPos", I32, [PTR, PTR, I32, I32, I32, I32, I32], handle, ir.Constant(PTR, None),
                    e.c(0, I32), e.c(0, I32), outer_width, outer_height,
                    e.c(SWP_NOZORDER | SWP_NOMOVE | SWP_NOACTIVATE, I32))
            e.helper("alk_ui_layout", number)
            _user32(e, "ShowWindow", I32, [PTR, I32], handle, e.c(SW_SHOW, I32))
            _user32(e, "UpdateWindow", I32, [PTR], handle)
            e.b.store(e.b.add(e.b.load(windows, typ=I64), e.c(1)), windows)
    e.ret(ir.Constant(BOOL, 1))


# --- what happens -----------------------------------------------------------------------------------------------

@_helper("alk_ui_proc", I64, PTR, I32, I64, I64)
def _proc(rt: Runtime, fn: ir.Function) -> None:
    """Windows calls this for everything that happens to one of Alankar's windows."""
    e = Emit(rt, fn)
    handle, message, wparam, lparam = fn.args
    is_ = lambda value: e.b.icmp_unsigned("==", message, e.c(value, I32))
    with e.when(is_(WM_COMMAND)):
        number = e.b.and_(wparam, e.c(0xFFFF))
        code = e.b.and_(e.b.lshr(wparam, e.c(16)), e.c(0xFFFF))
        known = e.b.and_(e.b.icmp_signed(">", number, e.c(0)),
                         e.b.icmp_signed("<=", number, e.b.load(_count(rt), typ=I64)))
        with e.when(known):
            kind = _get(e, "kind", number)
            from_it = e.b.icmp_signed("==", lparam, _get(e, "handle", number))  # (not Enter or Escape)
            clicked = e.b.and_(e.b.and_(e.b.icmp_signed("==", kind, e.c(BUTTON)), from_it),
                               e.b.icmp_signed("==", code, e.c(0)))
            chosen = e.b.and_(e.b.icmp_signed("==", kind, e.c(MENU_ITEM)), e.b.icmp_signed("==", lparam, e.c(0)))
            picked = e.b.and_(e.b.and_(e.b.icmp_signed("==", kind, e.c(LIST)), from_it),
                              e.b.icmp_signed("==", code, e.c(LBN_SELCHANGE)))
            setting = e.b.load(rt.global_value("alk.ui.setting", I64), typ=I64)
            typed = e.b.and_(e.b.and_(e.b.icmp_signed("==", kind, e.c(TEXT_BOX)), from_it),
                             e.b.and_(e.b.icmp_signed("==", code, e.c(EN_CHANGE)),
                                      e.b.icmp_signed("==", setting, e.c(0))))
            with e.when(e.b.or_(e.b.or_(clicked, chosen), e.b.or_(picked, typed))):
                _user32(e, "PostMessageW", I32, [PTR, I32, I64, I64], handle, e.c(WM_APP, I32), number, e.c(0))
        e.ret(e.c(0))
    with e.when(is_(WM_SIZE)):
        window = _window_of(e, handle)
        with e.when(e.b.icmp_signed(">", window, e.c(0))):
            e.helper("alk_ui_layout", window)
        e.ret(e.c(0))
    with e.when(is_(WM_CTLCOLORSTATIC)):  # labels on the window's own colour
        _user32(e, "SetBkColor", I32, [PTR, I32], e.b.inttoptr(wparam, PTR),
                _user32(e, "GetSysColor", I32, [I32], e.c(COLOR_WINDOW, I32)))
        e.ret(e.b.ptrtoint(_user32(e, "GetSysColorBrush", PTR, [I32], e.c(COLOR_WINDOW, I32)), I64))
    with e.when(is_(WM_GETMINMAXINFO)):  # never so small that the rows don't fit
        window = _window_of(e, handle)
        with e.when(e.b.icmp_signed(">", window, e.c(0))):
            dpi = _dpi(e, handle)
            rect = e.malloc(16)
            e.store(e.c(0, I32), rect, 0, I32)
            e.store(e.c(0, I32), rect, 1, I32)
            e.store(e.b.trunc(_scaled(e, SMALLEST_WIDTH, dpi), I32), rect, 2, I32)
            e.store(e.b.trunc(_scaled(e, _natural_height(e, window, SMALLEST_LIST), dpi), I32), rect, 3, I32)
            has_menu = e.b.zext(e.b.icmp_unsigned("!=", _user32(e, "GetMenu", PTR, [PTR], handle),
                                                  ir.Constant(PTR, None)), I32)
            _user32(e, "AdjustWindowRectExForDpi", I32, [PTR, I32, I32, I32, I32], rect,
                    e.c(WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, I32), has_menu, e.c(0, I32), e.b.trunc(dpi, I32))
            info = e.b.inttoptr(lparam, PTR)  # MINMAXINFO: ptMinTrackSize is its 4th point
            e.store(e.b.sub(e.load(rect, 2, I32), e.load(rect, 0, I32)), info, 6, I32)
            e.store(e.b.sub(e.load(rect, 3, I32), e.load(rect, 1, I32)), info, 7, I32)
        e.ret(e.c(0))
    with e.when(is_(WM_DPICHANGED)):  # moved to a screen with other scaling: the size Windows suggests
        suggested = e.b.inttoptr(lparam, PTR)
        left, top = e.load(suggested, 0, I32), e.load(suggested, 1, I32)
        _user32(e, "SetWindowPos", I32, [PTR, PTR, I32, I32, I32, I32, I32], handle, ir.Constant(PTR, None),
                left, top, e.b.sub(e.load(suggested, 2, I32), left), e.b.sub(e.load(suggested, 3, I32), top),
                e.c(SWP_NOZORDER | SWP_NOACTIVATE, I32))
        e.ret(e.c(0))
    with e.when(is_(WM_DESTROY)):  # the last window closed: the program ends
        windows = rt.global_value("alk.ui.open", I64)
        e.b.store(e.b.sub(e.b.load(windows, typ=I64), e.c(1)), windows)
        window = _window_of(e, handle)
        with e.when(e.b.icmp_signed(">", window, e.c(0))):
            _put(e, "kind", window, e.c(0))  # (closed: no longer one of the program's windows)
        with e.when(e.b.icmp_signed("<=", e.b.load(windows, typ=I64), e.c(0))):
            _user32(e, "PostQuitMessage", VOID, [I32], e.c(0, I32))
        e.ret(e.c(0))
    e.ret(_user32(e, "DefWindowProcW", I64, [PTR, I32, I64, I64], handle, message, wparam, lparam))


@_helper("alk_ui_next_event", I64)
def _next_event(rt: Runtime, fn: ir.Function) -> None:
    """Wait for the next click (or choice, or typing): the number of the control it happened to, or 0 when the
    last window has been closed. Everything else that happens (drawing, keys, Tab between controls) is handled
    on the way."""
    e = Emit(rt, fn)
    message = e.malloc(48)  # MSG
    answer = e.var(I64, -1)
    e.loop(lambda: e.b.icmp_signed("<", e.get(answer), e.c(0)), lambda: _one_message(e, message, answer))
    e.ret(e.get(answer))


def _one_message(e: Emit, message: ir.Value, answer) -> None:
    null = ir.Constant(PTR, None)
    got = _user32(e, "GetMessageW", I32, [PTR, PTR, I32, I32], message, null, e.c(0, I32), e.c(0, I32))
    quitting = e.b.or_(e.b.icmp_signed("==", got, e.c(0, I32)), e.b.icmp_signed("==", got, e.c(-1, I32)))

    def quit_now():
        e.set(answer, 0)

    def handle():
        kind = e.b.load(_at(e, message, 8), typ=I32)

        def event():
            e.set(answer, e.b.load(_at(e, message, 16), typ=I64))

        def other():
            target = e.b.load(message, typ=PTR)
            root = _user32(e, "GetAncestor", PTR, [PTR, I32], target, e.c(2, I32))
            handled = e.var(I32, 0)
            with e.when(e.b.icmp_unsigned("!=", root, null)):  # Tab, and the arrow keys, between controls
                e.set(handled, _user32(e, "IsDialogMessageW", I32, [PTR, PTR], root, message))
            with e.when(e.b.icmp_signed("==", e.get(handled), e.c(0, I32))):
                _user32(e, "TranslateMessage", I32, [PTR], message)
                _user32(e, "DispatchMessageW", I64, [PTR], message)
        e.choose(e.b.icmp_unsigned("==", kind, e.c(WM_APP, I32)), event, other)
    e.choose(quitting, quit_now, handle)


@_helper("alk_ui_is_button", BOOL, I64)
def _is_button(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    [number] = fn.args
    inside = e.b.and_(e.b.icmp_signed(">", number, e.c(0)), e.b.icmp_signed("<", number, e.c(MOST)))
    safe = e.b.select(inside, number, e.c(0))
    e.ret(e.b.and_(inside, e.b.icmp_signed("==", _get(e, "kind", safe), e.c(BUTTON))))


# --- what controls show -----------------------------------------------------------------------------------------

def _is_kept(e: Emit, number: ir.Value) -> ir.Value:
    """Menus and menu items: their text is kept in the table (Windows has no window for them)."""
    kind = _get(e, "kind", number)
    return e.b.or_(e.b.icmp_signed("==", kind, e.c(MENU)), e.b.icmp_signed("==", kind, e.c(MENU_ITEM)))


@_helper("alk_ui_text", PTR, I64)
def _text(rt: Runtime, fn: ir.Function) -> None:
    """What a window (its title), button, text box or label shows now."""
    e = Emit(rt, fn)
    [number] = fn.args
    with e.when(_is_kept(e, number)):
        e.ret(e.b.inttoptr(_get(e, "text", number), PTR))
    handle = _handle(e, number)
    length = _user32(e, "GetWindowTextLengthW", I32, [PTR], handle)
    size = e.b.add(e.b.sext(length, I64), e.c(1))
    wide = e.malloc(e.b.mul(size, e.c(2)))
    e.store(e.c(0, I16), wide, 0, I16)
    _user32(e, "GetWindowTextW", I32, [PTR, PTR, I32], handle, wide, e.b.trunc(size, I32))
    e.ret(_utf8(e, wide))


@_helper("alk_ui_set_text", BOOL, I64, PTR)
def _set_text(rt: Runtime, fn: ir.Function) -> None:
    """Change what a window (its title), button, text box or label shows. (Not counted as typing.)"""
    e = Emit(rt, fn)
    number, text = fn.args
    setting = rt.global_value("alk.ui.setting", I64)
    e.b.store(e.c(1), setting)
    _user32(e, "SetWindowTextW", I32, [PTR, PTR], _handle(e, number), _wide(e, text))
    e.b.store(e.c(0), setting)
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_list_add", BOOL, I64, PTR, I64)
def _list_add(rt: Runtime, fn: ir.Function) -> None:
    """Add an item to the end of a list (or, at_start 1, to its start)."""
    e = Emit(rt, fn)
    number, text, at_start = fn.args
    message = e.b.select(e.b.icmp_signed("!=", at_start, e.c(0)), e.c(LB_INSERTSTRING, I32), e.c(LB_ADDSTRING, I32))
    _user32(e, "SendMessageW", I64, [PTR, I32, I64, I64], _handle(e, number), message, e.c(0),
            e.b.ptrtoint(_wide(e, text), I64))
    e.ret(ir.Constant(BOOL, 1))


def _item(e: Emit, handle: ir.Value, at: ir.Value) -> ir.Value:
    length = _send(e, handle, LB_GETTEXTLEN, at, 0)
    wide = e.malloc(e.b.mul(e.b.add(length, e.c(2)), e.c(2)))
    e.store(e.c(0, I16), wide, 0, I16)
    _send(e, handle, LB_GETTEXT, at, e.b.ptrtoint(wide, I64))
    return _utf8(e, wide)


@_helper("alk_ui_choice", PTR, I64)
def _choice(rt: Runtime, fn: ir.Function) -> None:
    """The item chosen in a list, or "" when none is."""
    e = Emit(rt, fn)
    [number] = fn.args
    handle = _handle(e, number)
    at = _send(e, handle, LB_GETCURSEL, 0, 0)
    with e.when(e.b.icmp_signed("<", at, e.c(0))):
        e.ret(e.text(""))
    e.ret(_item(e, handle, at))


@_helper("alk_ui_items", PTR, I64)
def _items(rt: Runtime, fn: ir.Function) -> None:
    """Every item of a list, as a list of text."""
    e = Emit(rt, fn)
    [number] = fn.args
    handle = _handle(e, number)
    count = _send(e, handle, LB_GETCOUNT, 0, 0)
    count = e.b.select(e.b.icmp_signed("<", count, e.c(0)), e.c(0), count)
    made = e.helper("alk_list_new", count)
    with e.counting(0, count) as at:
        e.helper("alk_list_push", made, e.b.ptrtoint(_item(e, handle, at), I64))
    e.ret(made)


@_helper("alk_ui_clear", BOOL, I64)
def _clear(rt: Runtime, fn: ir.Function) -> None:
    """Take every item out of a list; or empty a text box or label."""
    e = Emit(rt, fn)
    [number] = fn.args

    def empty_list():
        _send(e, _handle(e, number), LB_RESETCONTENT, 0, 0)

    def empty_text():
        e.helper("alk_ui_set_text", number, e.text(""))
    e.choose(e.b.icmp_signed("==", _get(e, "kind", number), e.c(LIST)), empty_list, empty_text)
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_close", BOOL, I64)
def _close(rt: Runtime, fn: ir.Function) -> None:
    """Close a window (the program ends when the last one is closed)."""
    e = Emit(rt, fn)
    [number] = fn.args
    with e.when(e.b.icmp_signed("==", _get(e, "kind", number), e.c(WINDOW))):  # (not one closed already)
        _send(e, _handle(e, number), WM_CLOSE, 0, 0)
    e.ret(ir.Constant(BOOL, 1))


@_helper("alk_ui_stop_box", VOID, PTR)
def _stop_box(rt: Runtime, fn: ir.Function) -> None:
    """A program with a window stopped with a message: show it in a box, since there is no console to read it
    in. (Not when its messages go somewhere already, to a file or another program: then nobody is waiting to
    click OK.)"""
    e = Emit(rt, fn)
    [message] = fn.args
    if rt.target == "linux":  # (GTK 4: alankar/bridges/linux/gtk_ui.c)
        e.b.call(rt.c_function("alkgtk_stop_box", VOID, [PTR]), [message])
        e.ret()
        return
    errors = _user32(e, "GetStdHandle", PTR, [I32], e.c(-12, I32))
    nowhere = e.b.icmp_signed("==", _user32(e, "GetFileType", I32, [PTR], errors), e.c(0, I32))
    with e.when(nowhere):
        _user32(e, "MessageBoxW", I32, [PTR, PTR, PTR, I32], ir.Constant(PTR, None), _wide(e, message),
                _wide_constant(rt, "The program stopped"), e.c(0x10, I32))
    e.ret()

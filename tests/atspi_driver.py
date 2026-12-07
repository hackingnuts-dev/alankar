"""Drive a running Alankar program's GTK 4 window on Linux, the way a screen reader can: through AT-SPI, Linux
desktops' accessibility bus. Run by the system's own Python (which has PyGObject and AT-SPI's bindings, from
python3-gi and gir1.2-atspi-2.0), not the project's: tests/window_driver_linux.py starts it and sends it one
command a line, as JSON, and reads one answer a line.

A control is found again for each command, by its kind and its place among the controls of that kind (in the
window's order: row by row), so nothing is kept between commands that the program could change.

Sizes: GTK can't be resized by another program on Wayland, so the tests run programs on X11 (XWayland), and the
window is resized through X11 itself (libX11, with ctypes), allowing for GTK's own shadow around the window.
"""

from __future__ import annotations

import ctypes
import json
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi  # noqa: E402

KINDS = {"push button": "Button", "button": "Button", "text": "Edit", "label": "Static", "list": "ListBox"}
BUTTONS = ("button", "push button")   # (AT-SPI 2.56 and later call it "button"; 2.52, Ubuntu 24.04's, "push button")


def kids(a) -> list:
    """An accessible's children (leaving out any that went while they were being read: a menu closing)."""
    found = []
    for i in range(a.get_child_count()):
        try:
            child = a.get_child_at_index(i)
        except Exception:  # noqa: BLE001
            child = None
        if child is not None:
            found.append(child)
    return found


def application(pid: int):
    desktop = Atspi.get_desktop(0)
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app is not None and app.get_process_id() == pid:
            app.set_cache_mask(Atspi.Cache.NONE)  # (asked afresh each time: what the program has just changed)
            app.clear_cache()
            return app
    return None


def frame_of(pid: int):
    app = application(pid)
    if app is None:
        return None
    for i in range(app.get_child_count()):
        child = app.get_child_at_index(i)
        if child.get_role_name() == "frame":
            return child
    return None


def parts(pid: int):
    """The window's inside (its controls, under the menu bar if it has one) and its menu bar's menus."""
    for _ in range(100):  # (a moment while a menu closes, when the window's parts can't all be read)
        frame = frame_of(pid)
        inside = [child for child in kids(frame) if child.get_role_name() != "grouping"] if frame else []
        if inside:  # (the grouping: GTK's title bar)
            return frame, inside[0]
        time.sleep(0.02)
    raise AssertionError("the window's inside couldn't be read")


def menu_buttons(inside):
    found = []

    def walk(a):
        if a.get_role_name() == "toggle button":
            found.append(a)
            return
        if a.get_role_name() in KINDS and a.get_role_name() not in BUTTONS:
            return
        for child in kids(a):
            walk(child)
    walk(inside)
    return found


def is_menu_button(a) -> bool:
    """A menu on the window's menu bar: a button with a toggle button inside (gtk_ui.c)."""
    return any(child.get_role_name() == "toggle button" for child in kids(a))


def controls(inside) -> list[tuple[str, object]]:
    found = []

    def walk(a):
        role = a.get_role_name()
        if role in BUTTONS and is_menu_button(a):
            return
        if role in KINDS:
            found.append((KINDS[role], a))
            return  # (not the label inside a button, nor a list's items)
        if role in ("toggle button", "menu"):
            return
        for child in kids(a):
            walk(child)
    walk(inside)
    return found


def text_of(kind: str, a) -> str:
    if kind == "Edit":  # (to its length, not -1: GTK 4.14's (Ubuntu 24.04's) text boxes give nothing for -1)
        return Atspi.Text.get_text(a, 0, Atspi.Text.get_character_count(a))
    return a.get_name() or ""


def items_of(listbox) -> list:
    rows = kids(listbox)
    return [(row, row.get_child_at_index(0).get_name() if row.get_child_count() else "") for row in rows]


def extents(a):
    e = a.get_extents(Atspi.CoordType.WINDOW)
    return e.x, e.y, e.width, e.height


def bar_height(inside) -> int:
    buttons = menu_buttons(inside)
    return max((extents(b)[3] for b in buttons), default=0)


def find(pid: int, kind: str, index: int):
    _, inside = parts(pid)
    matching = [a for k, a in controls(inside) if k == kind]
    return matching[index]


def menu_name(button) -> str:
    """A menu button's name (GTK says it twice, 'File File', once its menu has been open: its label's and its
    own)."""
    name = (button.get_name() or "").strip()
    half = name[: len(name) // 2].strip()
    return half if half and name == f"{half} {half}" else name


def open_menu(pid: int, name: str, wanted: str | None = None):
    _, inside = parts(pid)
    buttons = [b for b in menu_buttons(inside) if menu_name(b) == name]
    if not buttons:
        raise AssertionError(f"no menu {name!r}: the menus are {[b.get_name() for b in menu_buttons(inside)]}")
    button = buttons[0]
    button.get_action_iface().do_action(0)
    for _ in range(100):
        time.sleep(0.02)
        app = application(pid)
        items = []

        def each(a):
            if a.get_role_name() == "menu item":
                items.append(a)
            for child in kids(a):
                each(child)
        each(app)
        if items and all(item.get_name() and item.get_state_set().contains(Atspi.StateType.SHOWING)
                         for item in items) and (wanted is None or any(i.get_name() == wanted for i in items)):
            return button, items  # (open, and not one closing)
    raise AssertionError(f"the menu {name!r} didn't open")


# --- X11: where the window is, and its size ----------------------------------------------------------------------

_x = None


def x11():
    global _x
    if _x is None:
        lib = ctypes.CDLL("libX11.so.6")
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XDefaultRootWindow.restype = ctypes.c_ulong
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XInternAtom.restype = ctypes.c_ulong
        lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        lib.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                                   ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
                                   ctypes.POINTER(ctypes.c_uint)]
        lib.XGetWindowProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long,
                                           ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
                                           ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
                                           ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                           ctypes.POINTER(ctypes.c_void_p)]
        lib.XResizeWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_uint, ctypes.c_uint]
        lib.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
        lib.XFlush.argtypes = [ctypes.c_void_p]
        lib.XFree.argtypes = [ctypes.c_void_p]
        display = lib.XOpenDisplay(None)
        if not display:
            raise AssertionError("no X11 display to resize windows on")
        _x = (lib, display)
    return _x


def _cardinals(window: int, name: bytes) -> list[int]:
    lib, display = x11()
    atom = lib.XInternAtom(display, name, 0)
    kind, format_, count, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), \
        ctypes.c_void_p()
    if lib.XGetWindowProperty(display, window, atom, 0, 16, 0, 0, ctypes.byref(kind), ctypes.byref(format_),
                              ctypes.byref(count), ctypes.byref(after), ctypes.byref(data)) != 0 or not data.value:
        return []
    values = [ctypes.cast(data, ctypes.POINTER(ctypes.c_long))[i] for i in range(count.value)]
    lib.XFree(data)
    return values


def x_window(pid: int) -> int:
    lib, display = x11()

    def children(window):
        root, parent, kids, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.POINTER(ctypes.c_ulong)(), \
            ctypes.c_uint()
        if not lib.XQueryTree(display, window, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(kids),
                              ctypes.byref(count)):
            return []
        found = [kids[i] for i in range(count.value)]
        if kids:
            lib.XFree(kids)
        return found
    normal = lib.XInternAtom(display, b"_NET_WM_WINDOW_TYPE_NORMAL", 0)
    queue = [lib.XDefaultRootWindow(display)]
    while queue:
        window = queue.pop()
        if _cardinals(window, b"_NET_WM_PID") == [pid] and _cardinals(window, b"WM_STATE") and                 _cardinals(window, b"_NET_WM_WINDOW_TYPE") == [normal]:  # (the window the desktop manages, not a
            return window                                                # menu's)
        queue.extend(children(window))
    raise AssertionError(f"no X11 window for process {pid}")


def resize(pid: int, width: int, height: int) -> None:
    """Make the window's inside (under its menu bar) this size, as Windows' SetWindowPos makes the whole window."""
    frame, inside = parts(pid)
    lib, display = x11()
    window = x_window(pid)
    shadow = _cardinals(window, b"_GTK_FRAME_EXTENTS") or [0, 0, 0, 0]  # left, right, top, bottom
    title = extents(inside)[1]  # (GTK's own title bar, above the inside)
    lib.XResizeWindow(display, window, max(1, width + shadow[0] + shadow[1]),
                      max(1, height + title + bar_height(inside) + shadow[2] + shadow[3]))
    lib.XFlush(display)
    time.sleep(0.3)


class ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 5), ("_rest", ctypes.c_long * 12)]


def close(pid: int) -> None:
    """Ask the window to close, as the desktop does when its close button is clicked (WM_DELETE_WINDOW)."""
    lib, display = x11()
    window = x_window(pid)
    message = ClientMessage(type=33, window=window, message_type=lib.XInternAtom(display, b"WM_PROTOCOLS", 0),
                            format=32)
    message.data[0] = lib.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
    lib.XSendEvent(display, window, 0, 0, ctypes.byref(message))
    lib.XFlush(display)


# --- the commands -------------------------------------------------------------------------------------------------

def answer(command: dict):
    pid = command["pid"]
    what = command["do"]
    if what == "window":  # is its window up yet?
        frame = frame_of(pid)
        return frame is not None and frame.get_child_count() > 0
    if what == "controls":
        _, inside = parts(pid)
        top_left = extents(inside)
        bar = bar_height(inside)
        out, seen = [], {}
        for kind, a in controls(inside):
            x, y, w, h = extents(a)
            out.append({"kind": kind, "index": seen.get(kind, 0), "text": text_of(kind, a),
                        "place": [x - top_left[0], y - top_left[1] - bar, w, h]})
            seen[kind] = seen.get(kind, 0) + 1
        return out
    if what == "text":
        a = find(pid, command["kind"], command["index"])
        return text_of(command["kind"], a)
    if what == "click":
        find(pid, command["kind"], command["index"]).get_action_iface().do_action(0)
        return True
    if what == "type":
        return Atspi.EditableText.set_text_contents(find(pid, "Edit", command["index"]), command["text"])
    if what == "items":
        return [name for _, name in items_of(find(pid, "ListBox", command["index"]))]
    if what == "choose":
        listbox = find(pid, "ListBox", command["index"])
        return Atspi.Selection.select_child(listbox, command["position"])
    if what == "tree":  # (the whole window as AT-SPI gives it: for a test's message when something isn't found)
        lines = []

        def walk(a, depth):
            x, y, w, h = extents(a)
            lines.append(f"{'  ' * depth}{a.get_role_name()} {a.get_name()!r} at {x},{y} {w}x{h}")
            for child in kids(a):
                walk(child, depth + 1)
        walk(frame_of(pid), 0)
        return "\n".join(lines)
    if what == "menus":
        _, inside = parts(pid)
        out = {}
        for button in menu_buttons(inside):
            name = menu_name(button)
            toggle, items = open_menu(pid, name)
            out[name] = [item.get_name() for item in items]
            toggle.get_action_iface().do_action(0)  # (closed again)
            time.sleep(0.1)
        return out
    if what == "choose menu":
        _, items = open_menu(pid, command["menu"], command["item"])
        item = next(item for item in items if item.get_name() == command["item"])
        item.get_action_iface().do_action(0)
        for _ in range(100):  # (chosen once the menu has closed again: gtk_ui.c closes it as it hands it over)
            try:
                if not item.get_state_set().contains(Atspi.StateType.SHOWING):
                    break
            except Exception:  # noqa: BLE001 (gone already)
                break
            time.sleep(0.02)
        return True
    if what == "title":
        return frame_of(pid).get_name()
    if what == "size":
        _, inside = parts(pid)
        x, y, w, h = extents(inside)
        return [w, h - bar_height(inside)]
    if what == "resize":
        resize(pid, command["width"], command["height"])
        return True
    if what == "close":
        close(pid)
        return True
    if what == "ping":  # answered only when the program's loop is waiting again (its steps have run)
        return frame_of(pid) is not None
    raise ValueError(what)


def main() -> None:
    for line in sys.stdin:
        try:
            result = {"ok": answer(json.loads(line))}
        except Exception as mistake:  # noqa: BLE001 (said back to the test, which fails with it)
            result = {"error": f"{type(mistake).__name__}: {mistake}"}
        sys.stdout.write(json.dumps(result) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()

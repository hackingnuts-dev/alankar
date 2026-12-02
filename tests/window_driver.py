"""Drive a running Alankar program's window from a test, the way a person would, through Windows itself:
find the window, click its buttons, type in its text boxes, choose in its lists and menus, read what its
controls show, make it bigger, and close it."""

from __future__ import annotations

import ctypes
import subprocess
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # (sizes in real pixels, like the program's own)
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
for name, args, result in [
    ("EnumWindows", [WNDENUMPROC, wintypes.LPARAM], wintypes.BOOL),
    ("EnumChildWindows", [wintypes.HWND, WNDENUMPROC, wintypes.LPARAM], wintypes.BOOL),
    ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
    ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
    ("GetClassNameW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
    ("SendMessageW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t),
    ("PostMessageW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], wintypes.BOOL),
    ("GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
    ("GetClientRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
    ("MapWindowPoints", [wintypes.HWND, wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.UINT], ctypes.c_int),
    ("SetWindowPos", [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                      wintypes.UINT], wintypes.BOOL),
    ("GetDlgCtrlID", [wintypes.HWND], ctypes.c_int),
    ("GetMenu", [wintypes.HWND], wintypes.HMENU),
    ("GetSubMenu", [wintypes.HMENU, ctypes.c_int], wintypes.HMENU),
    ("GetMenuItemCount", [wintypes.HMENU], ctypes.c_int),
    ("GetMenuItemID", [wintypes.HMENU, ctypes.c_int], wintypes.UINT),
    ("GetMenuStringW", [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT], ctypes.c_int),
    ("GetDpiForWindow", [wintypes.HWND], wintypes.UINT),
]:
    getattr(user32, name).argtypes, getattr(user32, name).restype = args, result

WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH, WM_CLOSE, WM_COMMAND, BM_CLICK = 0x0C, 0x0D, 0x0E, 0x10, 0x111, 0xF5
LB_GETCOUNT, LB_GETTEXT, LB_GETTEXTLEN, LB_SETCURSEL, LBN_SELCHANGE, EN_CHANGE = 0x18B, 0x189, 0x18A, 0x186, 1, 0x300


@dataclass
class Control:
    handle: int
    kind: str      # Button, Edit, Static, ListBox
    number: int    # the number the program knows it by

    @property
    def text(self) -> str:
        size = user32.SendMessageW(self.handle, WM_GETTEXTLENGTH, 0, 0) + 1
        buffer = ctypes.create_unicode_buffer(size)
        user32.SendMessageW(self.handle, WM_GETTEXT, size, ctypes.addressof(buffer))
        return buffer.value


class Window:
    def __init__(self, process: subprocess.Popen, handle: int):
        self.process, self.handle = process, handle

    def controls(self) -> list[Control]:
        found: list[Control] = []

        def each(child, _):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(child, name, 64)
            found.append(Control(child, name.value, user32.GetDlgCtrlID(child)))
            return True
        user32.EnumChildWindows(self.handle, WNDENUMPROC(each), 0)
        return found

    def find(self, kind: str, text: str | None = None, index: int = 0) -> Control:
        matching = [c for c in self.controls() if c.kind.lower() == kind.lower() and (text is None or c.text == text)]
        assert len(matching) > index, f"no {kind} {text!r} in {[(c.kind, c.text) for c in self.controls()]}"
        return matching[index]

    def click(self, text: str) -> None:
        """Click the button showing this text, and wait until the program has run its steps."""
        user32.SendMessageW(self.find("Button", text).handle, BM_CLICK, 0, 0)
        self.settle()

    def type_into(self, box: Control, text: str) -> None:
        """Type into a text box (as if a person had: the program is told it changed)."""
        buffer = ctypes.create_unicode_buffer(text)
        user32.SendMessageW(box.handle, WM_SETTEXT, 0, ctypes.addressof(buffer))  # (sends EN_CHANGE itself)
        self.settle()

    def choose(self, listbox: Control, position: int) -> None:
        """Choose an item of a list (from 0), as a click on it would."""
        user32.SendMessageW(listbox.handle, LB_SETCURSEL, position, 0)
        user32.SendMessageW(self.handle, WM_COMMAND, (LBN_SELCHANGE << 16) | listbox.number, listbox.handle)
        self.settle()

    def items(self, listbox: Control) -> list[str]:
        out = []
        for i in range(user32.SendMessageW(listbox.handle, LB_GETCOUNT, 0, 0)):
            buffer = ctypes.create_unicode_buffer(user32.SendMessageW(listbox.handle, LB_GETTEXTLEN, i, 0) + 1)
            user32.SendMessageW(listbox.handle, LB_GETTEXT, i, ctypes.addressof(buffer))
            out.append(buffer.value)
        return out

    def menu(self) -> dict[str, list[tuple[str, int]]]:
        """Each menu's name -> its items' (text, number)."""
        bar, out = user32.GetMenu(self.handle), {}
        for i in range(user32.GetMenuItemCount(bar) if bar else 0):
            name = ctypes.create_unicode_buffer(64)
            user32.GetMenuStringW(bar, i, name, 64, 0x400)
            popup = user32.GetSubMenu(bar, i)
            items = []
            for j in range(user32.GetMenuItemCount(popup)):
                text = ctypes.create_unicode_buffer(64)
                user32.GetMenuStringW(popup, j, text, 64, 0x400)
                items.append((text.value, user32.GetMenuItemID(popup, j)))
            out[name.value] = items
        return out

    def choose_menu(self, menu: str, item: str) -> None:
        number = dict(self.menu()[menu])[item]
        user32.SendMessageW(self.handle, WM_COMMAND, number, 0)
        self.settle()

    @property
    def title(self) -> str:
        return Control(self.handle, "", 0).text

    def client_size(self) -> tuple[int, int]:
        r = wintypes.RECT()
        user32.GetClientRect(self.handle, ctypes.byref(r))
        return r.right, r.bottom

    def resize(self, width: int, height: int) -> None:
        user32.SetWindowPos(self.handle, None, 0, 0, width, height, 0x2 | 0x4 | 0x10)
        self.settle()

    def place(self, control: Control) -> tuple[int, int, int, int]:
        """Where a control is inside the window: left, top, width, height (in pixels)."""
        r = wintypes.RECT()
        user32.GetWindowRect(control.handle, ctypes.byref(r))
        user32.MapWindowPoints(None, self.handle, ctypes.byref(r), 2)
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    @property
    def dpi(self) -> int:
        return user32.GetDpiForWindow(self.handle) or 96

    def settle(self) -> None:
        """Let the program handle what was posted to it (its steps run in its own loop, after the click)."""
        user32.SendMessageW(self.handle, 0, 0, 0)  # WM_NULL: answered only once the program reads its messages
        time.sleep(0.05)
        user32.SendMessageW(self.handle, 0, 0, 0)

    def close(self, timeout: float = 10) -> subprocess.CompletedProcess:
        user32.PostMessageW(self.handle, WM_CLOSE, 0, 0)
        return finish(self.process, timeout)


def finish(process: subprocess.Popen, timeout: float = 10) -> subprocess.CompletedProcess:
    out, err = process.communicate(timeout=timeout)
    return subprocess.CompletedProcess(process.args, process.returncode, out, err)


def start(exe: Path, cwd: Path | None = None, timeout: float = 10) -> Window:
    """Run a program and wait for its first window to appear."""
    process = subprocess.Popen([str(exe)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, cwd=cwd)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        found = []

        def each(handle, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if pid.value == process.pid and user32.IsWindowVisible(handle):
                found.append(handle)
            return True
        user32.EnumWindows(WNDENUMPROC(each), 0)
        if found:
            window = Window(process, found[0])
            window.settle()
            return window
        if process.poll() is not None:
            out, err = process.communicate()
            raise AssertionError(f"the program ended without a window (code {process.returncode}): "
                                 f"{out.decode(errors='replace')}{err.decode(errors='replace')}")
        time.sleep(0.05)
    process.kill()
    raise AssertionError("no window appeared")

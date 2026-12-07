"""Drive a running Alankar program's window on Linux (GTK 4) from a test: the same as tests/window_driver.py does
on Windows (find the window, click its buttons, type in its text boxes, choose in its lists and menus, read what its
controls show, make it bigger, and close it), through AT-SPI, Linux desktops' accessibility bus, as a screen reader
would. tests/atspi_driver.py does the talking, in the system's own Python (which has AT-SPI's bindings)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).parent
SYSTEM_PYTHON = "/usr/bin/python3"
_driver: subprocess.Popen | None = None


def ready() -> str | None:
    """Why windows can't be tested here, or None if they can."""
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        return "there is no desktop to show windows on (no WAYLAND_DISPLAY or DISPLAY)"
    if not os.environ.get("DISPLAY"):
        return "the tests resize windows through X11 (XWayland), and DISPLAY isn't set"
    if not Path(SYSTEM_PYTHON).exists():
        return "the system's own Python (/usr/bin/python3) isn't there"
    found = subprocess.run([SYSTEM_PYTHON, "-c", "import gi; gi.require_version('Atspi', '2.0')"],
                           capture_output=True)
    if found.returncode != 0:
        return "AT-SPI's Python bindings aren't installed (sudo apt install python3-gi gir1.2-atspi-2.0)"
    if shutil.which("pkg-config") is None or subprocess.run(["pkg-config", "--exists", "gtk4"]).returncode != 0:
        return "GTK 4 isn't installed for building (sudo apt install libgtk-4-dev)"
    return None


# A button GTK 4 is asked to press (by AT-SPI, as by the keyboard) shows itself pressed for a quarter of a second,
# and only then is clicked; asked again meanwhile, it does nothing. So each click waits that long.
PRESSED = 0.3


def _ask(**command):
    global _driver
    if _driver is None or _driver.poll() is not None:
        _driver = subprocess.Popen([SYSTEM_PYTHON, str(HERE / "atspi_driver.py")], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, text=True, bufsize=1)
    _driver.stdin.write(json.dumps(command) + "\n")
    _driver.stdin.flush()
    said = json.loads(_driver.stdout.readline())
    if "error" in said:
        raise AssertionError(f"driving the window: {said['error']}")
    return said["ok"]


@dataclass
class Control:
    window: "Window"
    kind: str      # Button, Edit, Static, ListBox (as Windows calls them)
    index: int     # its place among the window's controls of its kind

    @property
    def text(self) -> str:
        return _ask(pid=self.window.process.pid, do="text", kind=self.kind, index=self.index)


class Window:
    def __init__(self, process: subprocess.Popen):
        self.process = process

    def _ask(self, **command):
        return _ask(pid=self.process.pid, **command)

    def controls(self) -> list[Control]:
        return [Control(self, c["kind"], c["index"]) for c in self._ask(do="controls")]

    def find(self, kind: str, text: str | None = None, index: int = 0) -> Control:
        found = self._ask(do="controls")
        matching = [c for c in found if c["kind"].lower() == kind.lower() and (text is None or c["text"] == text)]
        assert len(matching) > index, f"no {kind} {text!r} in {[(c['kind'], c['text']) for c in found]}"
        return Control(self, matching[index]["kind"], matching[index]["index"])

    def click(self, text: str) -> None:
        """Click the button showing this text, and wait until the program has run its steps."""
        button = self.find("Button", text)
        self._ask(do="click", kind="Button", index=button.index)
        time.sleep(PRESSED)
        self.settle()

    def type_into(self, box: Control, text: str) -> None:
        self._ask(do="type", index=box.index, text=text)
        self.settle()

    def choose(self, listbox: Control, position: int) -> None:
        self._ask(do="choose", index=listbox.index, position=position)
        self.settle()

    def items(self, listbox: Control) -> list[str]:
        return self._ask(do="items", index=listbox.index)

    def menu(self) -> dict[str, list[str]]:
        """Each menu's name -> its items' text."""
        menus = self._ask(do="menus")
        if not menus:  # (every window asked about has menus: the tree shows what AT-SPI gave instead)
            raise AssertionError("no menus found in the window, which AT-SPI gives as:\n" + self.tree())
        return menus

    def tree(self) -> str:
        return self._ask(do="tree")

    def choose_menu(self, menu: str, item: str) -> None:
        self._ask(do="choose menu", menu=menu, item=item)
        self.settle()

    @property
    def title(self) -> str:
        return self._ask(do="title")

    def client_size(self) -> tuple[int, int]:
        width, height = self._ask(do="size")
        return width, height

    def resize(self, width: int, height: int) -> None:
        self._ask(do="resize", width=width, height=height)
        self.settle()

    def place(self, control: Control) -> tuple[int, int, int, int]:
        """Where a control is inside the window (under its menu bar): left, top, width, height."""
        found = [c for c in self._ask(do="controls") if c["kind"] == control.kind and c["index"] == control.index]
        return tuple(found[0]["place"])

    @property
    def dpi(self) -> int:
        return 96  # (GTK measures in points already: its scaling is its own)

    def settle(self) -> None:
        """Let the program handle what happened (its steps run in its own loop, which answers AT-SPI only once
        they have run)."""
        for _ in range(3):
            time.sleep(0.05)
            if self.process.poll() is None:
                try:
                    self._ask(do="ping")
                except AssertionError:
                    pass  # (it closed meanwhile)

    def close(self, timeout: float = 10) -> subprocess.CompletedProcess:
        self._ask(do="close")
        return finish(self.process, timeout)


def finish(process: subprocess.Popen, timeout: float = 10) -> subprocess.CompletedProcess:
    out, err = process.communicate(timeout=timeout)
    return subprocess.CompletedProcess(process.args, process.returncode, out, err)


def start(exe: Path, cwd: Path | None = None, timeout: float = 15) -> Window:
    """Run a program (on X11, so the tests can resize its window) and wait for its first window to appear."""
    env = {**os.environ, "GDK_BACKEND": "x11", "GSK_RENDERER": "cairo", "NO_AT_BRIDGE": "0"}
    process = subprocess.Popen([str(exe)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, cwd=cwd, env=env)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if _ask(pid=process.pid, do="window"):
            window = Window(process)
            window.settle()
            return window
        if process.poll() is not None:
            out, err = process.communicate()
            raise AssertionError(f"the program ended without a window (code {process.returncode}): "
                                 f"{out.decode(errors='replace')}{err.decode(errors='replace')}")
        time.sleep(0.1)
    process.kill()
    raise AssertionError("no window appeared")

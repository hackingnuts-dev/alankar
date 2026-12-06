"""The automation pillar's bridge: changes to files, planned, shown and agreed to before they are made, and undone;
and using other programs through Windows' own UI Automation.

    automation_common.c   what the others share: values, text, reading the person's answer
    automation_files.c    plan these changes: (move, rename, copy, delete, make folders), shown and asked about,
                          carried out only on yes, with an undo file; undo the changes in ...
    automation_ui.c       open a program, find a window, type, fill in a form, click, press keys, read; never on
                          websites, never passwords, and every click and key that could change or send something
                          asked about first

Everything is part of Windows (UI Automation, the shell's Recycle Bin): nothing is downloaded.

On Linux (linux_inputs, built by Zig): automation_common.c as it is; automation_files_posix.c (the same plans, with
Linux's paths and the desktop's Trash: a program that only plans changes is one static file); and
automation_ui_atspi.c, for a program that works other programs: AT-SPI, the desktops' accessibility bus (the
program is then linked with glibc and libatspi), with X11's XTest for keys and for clicking a control that has no
action of its own. Wayland lets no program do those in another's window: such a program says so.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
HEADER = HERE / "automation.h"
COMMON = HERE / "automation_common.c"
FILES = HERE / "automation_files.c"
UI = HERE / "automation_ui.c"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/utf-8", "/we4013", "/we4047", "/we4024"]
SYSTEM_LIBRARIES = ["user32.lib", "shell32.lib", "ole32.lib", "oleaut32.lib", "uiautomationcore.lib", "uuid.lib"]


def _compile(source: Path) -> Path:
    from ..build import compile_once
    return compile_once(source, [*FLAGS, f"/I{HERE}"], fingerprint_extra=HEADER.read_text(encoding="utf-8"))


def common_object() -> Path:
    return _compile(COMMON)


def files_object() -> Path:
    return _compile(FILES)


def ui_object() -> Path:
    return _compile(UI)


def link_inputs() -> list:
    return [common_object(), files_object(), ui_object(), *SYSTEM_LIBRARIES]


FILES_POSIX = HERE / "automation_files_posix.c"   # (planned changes to files on Linux: its paths and its Trash)
UI_ATSPI = HERE / "automation_ui_atspi.c"         # (other programs on Linux: AT-SPI, as screen readers use)


def linux_inputs(other_programs: bool = False) -> list:
    """The pillar built for Linux by Zig: planned changes to files (Alankar's own C, nothing else: a program that
    only plans changes stays one static file), and, for a program that works other programs, AT-SPI's side
    (libatspi, Linux desktops' accessibility bus; the program is then linked with glibc)."""
    from ..linux import compile_bridge, system_flags
    found = [compile_bridge(source, flags=[f"-I{HERE}"], parts=[HEADER]) for source in (COMMON, FILES_POSIX)]
    if other_programs:
        cflags, _ = system_flags(["atspi-2", "gobject-2.0"], "other programs (AT-SPI)")
        found.append(compile_bridge(UI_ATSPI, flags=[f"-I{HERE}", *cflags], parts=[HEADER]))
    return found

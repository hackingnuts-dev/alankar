"""The automation pillar's bridge: changes to files, planned, shown and agreed to before they are made, and undone;
and using other programs through Windows' own UI Automation.

    automation_common.c   what the others share: values, text, reading the person's answer
    automation_files.c    plan these changes: (move, rename, copy, delete, make folders), shown and asked about,
                          carried out only on yes, with an undo file; undo the changes in ...
    automation_ui.c       open a program, find a window, type, fill in a form, click, press keys, read; never on
                          websites, never passwords, and every click and key that could change or send something
                          asked about first

Everything is part of Windows (UI Automation, the shell's Recycle Bin): nothing is downloaded.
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

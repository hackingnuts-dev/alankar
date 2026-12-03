"""Where Alankar builds a program it runs itself (alankar run, test and debug, the interactive prompt, the parity
check): a fresh folder, removed afterwards.

By default that is the system's temporary folder. With ALANKAR_WORK_FOLDER set, it is a folder inside that one
instead. The test suite sets it to the project's test-output folder (tests/conftest.py), so every program the
tests build is built inside the project, never in the temporary folder. The speed tests build in bench/build
(see tools/bench.py).
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SETTING = "ALANKAR_WORK_FOLDER"


def new_work_folder(prefix: str) -> Path:
    base = os.environ.get(SETTING)
    if base:
        Path(base).mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=prefix, dir=base))
    return Path(tempfile.mkdtemp(prefix=prefix))


def remove_when_free(folder: Path) -> None:
    """Remove a folder, waiting (a few seconds at most) for a program in it to end: a program that changed the
    computer leaves a copy of itself running for a moment, putting the changes back (bridges/system/changes.c)."""
    for _ in range(50):
        try:
            shutil.rmtree(folder)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            time.sleep(0.1)
    shutil.rmtree(folder, ignore_errors=True)


@contextmanager
def work_folder(prefix: str) -> Iterator[Path]:
    folder = new_work_folder(prefix)
    try:
        yield folder
    finally:
        remove_when_free(folder)

"""The Python bridge: use a function from any Python library, described in plain English.

    use the Python function median from statistics, which takes a list of decimal numbers and gives back a decimal number
    show median of a list of 3, 1, 4, 1, 5

    use the Python function today from datetime.date, which takes nothing and gives back a Python value
    use the Python method isoformat, which takes a Python value and gives back text
    show isoformat of today

A Python function is used like a C function ('median of scores'), and the checker knows the kinds it takes
and gives back, from its sentence. Python runs inside the program (it is loaded from python3.dll the first
time it is needed), so everything the bridge does runs at Python speed: the compiler says so in a note on
each such line, and so does the editor.

Which Python: the one Alankar itself runs on, unless ALANKAR_PYTHON names another python.exe when the
program is built (for example one in a virtual environment with the libraries it needs). The built program
remembers that Python's folder and the folders its libraries are in; ALANKAR_PYTHON_HOME, when the program
runs, chooses another.

On Linux it is the same: the same Python is chosen (ALANKAR_PYTHON names a python3, a virtual environment's
too), and the program loads that Python's shared library (libpython3.X.so.1.0, which Linux's own Python has:
sudo apt install libpython3.14 if it doesn't) with dlopen, so it is linked with glibc, as Python is.
ALANKAR_PYTHON_HOME, when the program runs, names the folder another Python is in (or its library itself).

When Python raises an error (or gives back the wrong kind of value), it is a failure, so 'try to ... if that
fails' handles it, and otherwise the program stops with Python's own message.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..errors import AlankarError, BuildError
from ..kinds import Kind, ListKind, OutsideKind

GLUE = Path(__file__).with_name("python_bridge.c")
PYTHON_VALUE = OutsideKind("Python value", "a Python value")

# How the glue is told each value's kind (python_bridge.c: K_WHOLE, ...); a list is 16 more than its items.
KIND_CODES = {None: 0, Kind.WHOLE: 1, Kind.DECIMAL: 2, Kind.TEXT: 3, Kind.YES_NO: 4, PYTHON_VALUE: 5}
LIST_CODE = 16


def kind_code(kind) -> int:
    if isinstance(kind, ListKind):
        return LIST_CODE + KIND_CODES[kind.item]
    return KIND_CODES[kind]


@dataclass(frozen=True)
class PythonSetup:
    executable: str
    home: str               # the folder python3.dll is in
    version: str            # 3.14.2
    library_folders: tuple  # where its libraries are (site-packages), added when Python starts
    library: str = ""       # on Linux: its shared library (/usr/lib/x86_64-linux-gnu/libpython3.14.so.1.0)

    @property
    def config(self) -> str:
        """What the glue is told, built into the program: the home, then the library folders, one a line. (On
        Linux the first line is the library, a tab, then the home.)"""
        if self.library:
            return "\n".join((f"{self.library}\t{self.home}", *self.library_folders))
        return "\n".join((self.home, *self.library_folders))


_ASK = ("import json, site, sys; "
        "user = site.getusersitepackages(); "
        "print(json.dumps({'home': sys.base_prefix, 'version': sys.version.split()[0], "
        "'sites': site.getsitepackages() + [user]}))")


@cache
def python_setup() -> PythonSetup:
    """The Python a program built now will use (see the top of this file)."""
    if sys.platform.startswith("linux"):
        return _linux_setup()
    chosen = os.environ.get("ALANKAR_PYTHON") or getattr(sys, "_base_executable", "") or sys.executable
    try:
        said = subprocess.run([chosen, "-I", "-c", _ASK], capture_output=True, text=True, timeout=60)
        found = json.loads(said.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise BuildError(f"This program uses Python, but I couldn't run the Python at {chosen}. Set ALANKAR_PYTHON "
                         f"to a python.exe (3.10 or newer).") from None
    home = Path(found["home"])
    if not (home / "python3.dll").exists():
        raise BuildError(f"The Python at {chosen} has no python3.dll in {home}, so a program can't load it. Use a "
                         f"Python from python.org (3.10 or newer), and set ALANKAR_PYTHON to its python.exe.")
    if tuple(int(p) for p in found["version"].split(".")[:2]) < (3, 10):
        raise BuildError(f"The Python at {chosen} is {found['version']}; the Python bridge needs 3.10 or newer.")
    sites = tuple(dict.fromkeys(s for s in found["sites"] if Path(s).is_dir()))
    return PythonSetup(chosen, str(home), found["version"], sites)


_ASK_LINUX = ("import json, os, site, sys, sysconfig; "
              "user = site.getusersitepackages(); "
              "get = sysconfig.get_config_var; "
              "print(json.dumps({'home': sys.base_prefix, 'version': sys.version.split()[0], "
              "'sites': site.getsitepackages() + [user], 'shared': bool(get('Py_ENABLE_SHARED')), "
              "'library': os.path.join(get('LIBDIR') or '', get('INSTSONAME') or '')}))")


def _linux_setup() -> PythonSetup:
    """On Linux: the same choice (the Python Alankar runs on, or ALANKAR_PYTHON's, such as a virtual environment's
    python3), and its shared library (libpython3.X.so.1.0), which the program loads when it first needs Python."""
    chosen = os.environ.get("ALANKAR_PYTHON") or getattr(sys, "_base_executable", "") or sys.executable
    try:
        said = subprocess.run([chosen, "-I", "-c", _ASK_LINUX], capture_output=True, text=True, timeout=60)
        found = json.loads(said.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise BuildError(f"This program uses Python, but I couldn't run the Python at {chosen}. Set ALANKAR_PYTHON "
                         f"to a python3 (3.10 or newer).") from None
    if tuple(int(p) for p in found["version"].split(".")[:2]) < (3, 10):
        raise BuildError(f"The Python at {chosen} is {found['version']}; the Python bridge needs 3.10 or newer.")
    library = Path(found["library"])
    if not library.is_file() and (Path(found["home"]) / "lib" / library.name).is_file():
        # (a Python made to be moved, such as python-build-standalone's inside a self-contained Alankar: its
        # recorded LIBDIR is where it was built, /install/lib; its library is in its own lib folder)
        library = Path(found["home"]) / "lib" / library.name
    major_minor = ".".join(found["version"].split(".")[:2])
    if not found["shared"]:
        raise BuildError(f"The Python at {chosen} was built without its shared library (libpython{major_minor}.so), "
                         f"so a program can't load it. Use Linux's own Python (/usr/bin/python3, or a virtual "
                         f"environment made from it), and set ALANKAR_PYTHON to it.")
    if not library.is_file():
        raise BuildError(f"The Python at {chosen} has no {library.name} in {library.parent}, so a program can't load "
                         f"it. Install it with: sudo apt install libpython{major_minor}")
    sites = tuple(dict.fromkeys(s for s in found["sites"] if Path(s).is_dir()))
    return PythonSetup(chosen, found["home"], found["version"], sites, str(library))


def linux_glue_object() -> Path:
    """The bridge's C, built for Linux by Zig (once), for glibc: Python's library is loaded with dlopen."""
    from .linux import compile_bridge
    return compile_bridge(GLUE)


def glue_object() -> Path:
    """The bridge's C, built (once) for linking into a program."""
    from .build import compile_once
    # (/we4013 and the others: a function used without being declared, or given the wrong kind of value, is an
    # error, not a warning: an undeclared getenv once cut a pointer to 32 bits and crashed the program)
    return compile_once(GLUE, ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/we4013", "/we4047", "/we4024"])


def is_python(function) -> bool:
    return bool(getattr(function, "python", "")) or bool(getattr(function, "method", False))


def where_from(function) -> str:
    """'statistics.median', or 'the method isoformat' (for messages and notes)."""
    if function.method:
        return f"the Python method {function.name}"
    return f"{function.python}.{function.name}"


def speed_note(line, function) -> AlankarError:
    """The label every bridged function carries: it runs at Python speed."""
    what = (f"'{function.name}' is a Python method" if function.method else
            f"'{function.name}' comes from Python's {function.python} library")
    note = AlankarError(f"{what}, so it runs through the Python bridge, at Python speed.", at=line,
                        why="Python runs inside the program for it; everything else in the program runs at full "
                            "speed.", warning=True)
    note.note = True
    return note


def notes_for(sentences) -> list[AlankarError]:
    """A note for each 'use the Python function ...' line (in the program, and in the files it uses)."""
    from ..reader.tree import UseC
    return [speed_note(s.line, s.function) for s in sentences
            if isinstance(s, UseC) and s.function is not None and is_python(s.function)]


def uses_python(sentences) -> bool:
    return bool(notes_for(sentences))

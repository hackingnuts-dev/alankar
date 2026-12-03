"""Version information in every program Alankar builds for Windows: the product name, company, version and
description that Explorer shows in a program's Properties (Details) and Task Manager shows as its name.

It is a VERSIONINFO resource: written as a resource script, compiled by Microsoft's resource compiler (rc.exe,
from the Windows SDK, beside the linker's other helpers) into a .res file, and linked into the program.

    alankar build game.alk --name "Space Rocks" --company "Asha's Games" --version 1.2 --description "A game"

Without them: the product name and description are the program's name (game), the version is 1.0.0.0, and no
company is given (Alankar doesn't guess whose program it is). Every program also says, in its comments, that it
was made with Alankar and which version.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..errors import AlankarError, BuildError

LANGUAGE = "040904B0"   # US English, Unicode: the block Windows reads first


@dataclass(frozen=True)
class About:
    """What a program says about itself. None: the default (see the module's notes)."""
    name: str | None = None
    company: str | None = None
    version: str | None = None
    description: str | None = None


def version_numbers(version: str | None) -> tuple[int, int, int, int]:
    """'1', '1.2', '1.2.3' or '1.2.3.4' as four numbers (Windows keeps each in 16 bits)."""
    if version is None:
        return (1, 0, 0, 0)
    parts = version.strip().split(".")
    if not 1 <= len(parts) <= 4 or not all(p.isdigit() for p in parts) or any(int(p) > 65535 for p in parts):
        raise AlankarError(f"'{version}' isn't a version Windows can keep.",
                           fix="Write it as up to four numbers with dots between, each up to 65535, such as 1.2 "
                               "or 2.0.1.")
    return tuple(int(p) for p in parts) + (0,) * (4 - len(parts))  # type: ignore[return-value]


def _text(value: str) -> str:
    """A string as the resource compiler reads it: quotes doubled, backslashes escaped, one line."""
    value = " ".join(value.split())
    return '"' + value.replace("\\", "\\\\").replace('"', '""') + '\\0"'


def resource_script(exe: Path, about: About) -> str:
    from .. import __version__
    numbers = version_numbers(about.version)
    dotted = ".".join(map(str, numbers))
    name = (about.name or exe.stem).strip() or exe.stem
    values = {
        "CompanyName": about.company,
        "FileDescription": (about.description or name),
        "FileVersion": dotted,
        "InternalName": exe.stem,
        "OriginalFilename": exe.name,
        "ProductName": name,
        "ProductVersion": dotted,
        "Comments": f"Made with Alankar {__version__}",
    }
    lines = ["1 VERSIONINFO",
             f"FILEVERSION {','.join(map(str, numbers))}",
             f"PRODUCTVERSION {','.join(map(str, numbers))}",
             "FILEFLAGSMASK 0x3fL", "FILEFLAGS 0x0L", "FILEOS 0x40004L", "FILETYPE 0x1L", "FILESUBTYPE 0x0L",
             "BEGIN",
             '    BLOCK "StringFileInfo"', "    BEGIN", f'        BLOCK "{LANGUAGE}"', "        BEGIN"]
    for key, value in values.items():
        if value and value.strip():
            lines.append(f'            VALUE "{key}", {_text(value)}')
    lines += ["        END", "    END",
              '    BLOCK "VarFileInfo"', "    BEGIN", '        VALUE "Translation", 0x409, 1200', "    END",
              "END", ""]
    return "\r\n".join(lines)


def rc_exe() -> Path:
    from .msvc_linker import find_msvc
    for folder in find_msvc().tool_dirs:
        if (folder / "rc.exe").exists():
            return folder / "rc.exe"
    raise BuildError("I couldn't find Microsoft's resource compiler (rc.exe), which puts a program's name and "
                     "version in it. It comes with the Windows SDK: install 'Visual Studio Build Tools' with the "
                     "'Desktop development with C++' workload.")


def version_resource(exe: Path, about: About, work: Path) -> Path:
    """The program's version information, compiled to a .res file in `work` for the linker."""
    script = work / f"{exe.stem}_version.rc"
    script.write_text(resource_script(exe, about), encoding="utf-16")   # (UTF-16 with its mark: any language)
    res = script.with_suffix(".res")
    done = subprocess.run([str(rc_exe()), "/nologo", f"/fo{res}", str(script)], capture_output=True, text=True)
    if done.returncode != 0:
        raise BuildError(f"The resource compiler couldn't write the program's version information:\n"
                         f"{done.stdout}{done.stderr}".rstrip())
    return res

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

import struct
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


def version_values(exe: Path, about: About) -> tuple[tuple[int, int, int, int], dict[str, str]]:
    """The version's four numbers, and the texts Windows shows (only those given: no empty ones)."""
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
    return numbers, {key: " ".join(value.split()) for key, value in values.items() if value and value.strip()}


def resource_script(exe: Path, about: About) -> str:
    numbers, values = version_values(exe, about)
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


# --- the .res file, written here (for Zig's linker: no resource compiler is run) ---------------------------------
#
# A .res file is what a resource compiler makes from a script like the one above, and what a linker puts into a
# program: an empty first entry, then one entry for each resource. The version information is a VS_VERSIONINFO
# tree (Microsoft's "VS_VERSIONINFO structure" and "VS_FIXEDFILEINFO" pages): nodes of length, value length, type,
# a UTF-16 key and a value, each started on a 4-byte boundary. Writing it here takes a millisecond; running a
# resource compiler took a tenth of a second or more for every program built.

RT_VERSION, RT_MANIFEST = 16, 24
LANGUAGE_ID = 0x0409   # US English (LANGUAGE's first half)


def _pad(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % 4)


def _node(key: str, value: bytes = b"", value_length: int = 0, text: bool = True, children=()) -> bytes:
    """One node of the tree: wLength, wValueLength, wType (1: text), the key, its value, then its children."""
    body = _pad(struct.pack("<HHH", 0, value_length, 1 if text else 0) + (key + "\0").encode("utf-16-le"))
    body += value
    for child in children:
        body = _pad(body) + child
    return struct.pack("<H", len(body)) + body[2:]


def _entry(kind: int, number: int, data: bytes) -> bytes:
    """One resource in a .res file: its 32-byte header (kind and number given as numbers), then its data."""
    header = struct.pack("<II", len(data), 32) + struct.pack("<HHHH", 0xFFFF, kind, 0xFFFF, number) + \
        struct.pack("<IHHII", 0, 0x0030, LANGUAGE_ID, 0, 0)   # (0x0030: moveable and pure, as rc.exe writes)
    return _pad(header + data)


def version_info_bytes(exe: Path, about: About) -> bytes:
    numbers, values = version_values(exe, about)
    high = (numbers[0] << 16) | numbers[1]
    low = (numbers[2] << 16) | numbers[3]
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x00010000, high, low, high, low, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    strings = [_node(key, (value + "\0").encode("utf-16-le"), len(value) + 1) for key, value in values.items()]
    translation = struct.pack("<HH", 0x0409, 1200)
    return _node("VS_VERSION_INFO", fixed, len(fixed), text=False, children=[
        _node("StringFileInfo", children=[_node(LANGUAGE, children=strings)]),
        _node("VarFileInfo", children=[_node("Translation", translation, len(translation), text=False)])])


def resource_file(exe: Path, about: About, windowed: bool = False) -> bytes:
    """The whole .res file: the version information, and for a program with a window its manifest."""
    # (the empty first entry every .res file starts with: all zeros but its header's size and its "names")
    made = struct.pack("<II", 0, 32) + struct.pack("<HHHH", 0xFFFF, 0, 0xFFFF, 0) + b"\0" * 16
    made += _entry(RT_VERSION, 1, version_info_bytes(exe, about))
    if windowed:
        made += _entry(RT_MANIFEST, 1, MANIFEST.encode("utf-8"))
    return made


def rc_exe() -> Path:
    from .msvc_linker import find_msvc
    for folder in find_msvc().tool_dirs:
        if (folder / "rc.exe").exists():
            return folder / "rc.exe"
    raise BuildError("I couldn't find Microsoft's resource compiler (rc.exe), which puts a program's name and "
                     "version in it. It comes with the Windows SDK: install 'Visual Studio Build Tools' with the "
                     "'Desktop development with C++' workload.")


# What a program with a window says about itself to Windows: version 6 of the common controls, so its buttons and
# text boxes look like Windows 10 and 11's own (Microsoft's linker writes the same with /MANIFESTDEPENDENCY).
MANIFEST = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <dependency>
    <dependentAssembly>
      <assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0"
                        processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/>
    </dependentAssembly>
  </dependency>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security>
      <requestedPrivileges>
        <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
      </requestedPrivileges>
    </security>
  </trustInfo>
</assembly>
"""


def version_resource(exe: Path, about: About, work: Path, windowed: bool = False) -> Path:
    """The program's version information (and, with a window, its manifest), compiled to a .res file in `work`
    for the linker: by Zig's resource compiler, or Microsoft's with ALANKAR_TOOLCHAIN=msvc."""
    from .zig_windows import use_msvc
    if not use_msvc():
        res = work / f"{exe.stem}_version.res"
        res.write_bytes(resource_file(exe, about, windowed))
        return res
    script = work / f"{exe.stem}_version.rc"
    script.write_text(resource_script(exe, about), encoding="utf-16")   # (UTF-16 with its mark: any language)
    res = script.with_suffix(".res")
    done = subprocess.run([str(rc_exe()), "/nologo", f"/fo{res}", str(script)], capture_output=True, text=True)
    if done.returncode != 0:
        raise BuildError(f"The resource compiler couldn't write the program's version information:\n"
                         f"{done.stdout}{done.stderr}".rstrip())
    return res

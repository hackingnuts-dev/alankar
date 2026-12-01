"""Back end, part 2: link an object file into a Windows .exe with Microsoft's linker.

LLVM produces machine code for our program, but a runnable .exe also needs
the start-up code and the C runtime (puts, printf). Microsoft's link.exe
joins them. It comes with "Visual Studio Build Tools" (the "Desktop
development with C++" workload), which we locate with vswhere.

We link the C runtime statically (libcmt, libucrt), so a built program runs on
any 64-bit Windows machine without installing anything.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..errors import BuildError

_INSTALL_HELP = (
    "Install 'Visual Studio Build Tools' with the 'Desktop development with C++' workload "
    "from https://visualstudio.microsoft.com/downloads/ and try again."
)

# Static C runtime + the Windows system library for console functions.
_LIBRARIES = [
    "libcmt.lib",                    # C start-up code (calls main)
    "libucrt.lib",                   # the Universal C runtime: puts, printf, ...
    "libvcruntime.lib",              # compiler support routines
    "legacy_stdio_definitions.lib",  # printf as a real function (newer headers inline it)
    "kernel32.lib",                  # Windows itself: SetConsoleOutputCP, ...
    "shell32.lib",                   # the words typed after the program's name (CommandLineToArgvW)
    "wininet.lib",                   # getting web pages
]


@dataclass(frozen=True)
class MsvcToolchain:
    link_exe: Path
    library_dirs: tuple[Path, ...]


@cache
def find_msvc() -> MsvcToolchain:
    vs_root = _find_visual_studio()
    version_file = vs_root / "VC/Auxiliary/Build/Microsoft.VCToolsVersion.default.txt"
    if not version_file.exists():
        raise BuildError(f"Visual Studio at {vs_root} has no C++ tools. {_INSTALL_HELP}")
    msvc = vs_root / "VC/Tools/MSVC" / version_file.read_text().strip()
    link_exe = msvc / "bin/Hostx64/x64/link.exe"
    if not link_exe.exists():
        raise BuildError(f"Could not find the linker at {link_exe}. {_INSTALL_HELP}")
    sdk = _find_windows_sdk_libs()
    return MsvcToolchain(link_exe, (msvc / "lib/x64", sdk / "ucrt/x64", sdk / "um/x64"))


def _find_visual_studio() -> Path:
    program_files = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    vswhere = program_files / "Microsoft Visual Studio/Installer/vswhere.exe"
    if not vswhere.exists():
        raise BuildError(f"I couldn't find Visual Studio on this computer. {_INSTALL_HELP}")
    found = subprocess.run(
        [str(vswhere), "-latest", "-products", "*",
         "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath"],
        capture_output=True, text=True,
    ).stdout.strip().splitlines()
    if not found:
        raise BuildError(f"Visual Studio is installed, but without the C++ tools. {_INSTALL_HELP}")
    return Path(found[0])


def _find_windows_sdk_libs() -> Path:
    root = None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows Kits\Installed Roots") as key:
            root = Path(winreg.QueryValueEx(key, "KitsRoot10")[0]) / "Lib"
    except OSError:
        pass
    if root is None or not root.exists():
        root = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits/10/Lib"
    versions = sorted(
        (d for d in root.glob("10.*") if (d / "ucrt/x64/libucrt.lib").exists() and (d / "um/x64/kernel32.lib").exists()),
        key=lambda d: tuple(int(p) for p in d.name.split(".") if p.isdigit()),
    )
    if not versions:
        raise BuildError(f"I couldn't find the Windows SDK libraries under {root}. {_INSTALL_HELP}")
    return versions[-1]


def link(object_file: Path, exe_file: Path, extra: list | tuple = ()) -> None:
    """extra: .obj and .lib files with C functions the program uses."""
    tools = find_msvc()
    command = [
        str(tools.link_exe), "/NOLOGO", "/SUBSYSTEM:CONSOLE", "/MACHINE:X64",
        "/STACK:268435456",  # 256 MB for a sentence that uses itself deeply (only what is used is taken)
        f"/OUT:{exe_file}", str(object_file), *map(str, extra), *_LIBRARIES,
        *(f"/LIBPATH:{d}" for d in tools.library_dirs),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise BuildError(f"The linker failed:\n{result.stdout}{result.stderr}".rstrip())

"""Building a bridge's C or C++ glue once, and keeping it for every later build.

A bridge's glue is compiled with Microsoft's compiler (cl.exe, which comes with the Build Tools the linker
already needs). The result is kept in ~/.alankar/cache/bridges, named by a fingerprint of everything that
went into it (the source, the compiler, the settings), so a change to any of them builds it again and an
unchanged one is never built twice.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from functools import cache
from pathlib import Path

from ..errors import BuildError


def alankar_home() -> Path:
    """Where Alankar keeps what it downloads and builds for itself (ALANKAR_HOME, otherwise ~/.alankar)."""
    return Path(os.environ.get("ALANKAR_HOME") or Path.home() / ".alankar")


def cache_folder() -> Path:
    folder = alankar_home() / "cache" / "bridges"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def compile_once(source: Path, flags: list[str], output_suffix: str = ".obj", extra_inputs: list = (),
                 link_flags: list[str] = (), fingerprint_extra: str = "", named: str = "") -> Path:
    """Compile this C or C++ file (to a .obj, or with output_suffix '.dll' to a library), or give back the copy
    already made from exactly the same things. named: the file's own name (e.g. alankar_torch.dll, the name a
    program looks for), kept in a folder named by the fingerprint instead.

    The flags are Microsoft's compiler's (/O2 /MT ...). Zig's clang builds it (backend/zig_windows.py), in the
    same settings, unless the bridge is built against a library made by Microsoft's C++ (/MD: LibTorch,
    OpenCASCADE), whose C++ only Microsoft's compiler can join with, or ALANKAR_TOOLCHAIN=msvc says so."""
    from ..backend.zig_windows import use_msvc
    if not use_msvc() and not needs_microsofts_compiler(flags):
        return _compile_with_zig(Path(source).resolve(), flags, output_suffix, extra_inputs, link_flags,
                                 fingerprint_extra, named)
    from ..backend.msvc_linker import msvc_environment
    cl, env = msvc_environment()
    source = Path(source).resolve()  # (the compiler runs in its own folder)
    fingerprint = hashlib.sha256()
    for part in (source.read_bytes(), str(cl).encode(), "\0".join(flags).encode(),
                 "\0".join(map(str, extra_inputs)).encode(), "\0".join(link_flags).encode(),
                 fingerprint_extra.encode()):
        fingerprint.update(part)
        fingerprint.update(b"\1")
    made = cache_folder() / f"{source.stem}-{fingerprint.hexdigest()[:16]}{output_suffix}"
    if named:
        made = made.with_suffix("") / named
        made.parent.mkdir(exist_ok=True)
    if made.exists():
        return made
    work = made.with_suffix(".building")
    work.mkdir(exist_ok=True)
    if output_suffix == ".obj":
        command = [str(cl), "/nologo", "/c", *flags, str(source), f"/Fo:{work / made.name}"]
    else:
        command = [str(cl), "/nologo", *flags, str(source), f"/Fo:{work}\\", f"/Fe:{work / made.name}",
                   *map(str, extra_inputs), "/link", *link_flags]
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=work)
    if done.returncode != 0:
        raise BuildError(f"Microsoft's compiler couldn't build Alankar's {source.name}:\n"
                         f"{done.stdout}{done.stderr}".strip())
    for piece in work.iterdir():  # the .obj or .dll, and for a .dll its .lib (what a program links with)
        if piece.suffix.lower() in (".obj", ".dll", ".lib", ".exe"):
            target = made.with_suffix(piece.suffix) if piece.stem == made.stem else None
            if target is not None:
                os.replace(piece, target)
    for piece in work.iterdir():
        piece.unlink()
    work.rmdir()
    if not made.exists():
        raise BuildError(f"Microsoft's compiler ran, but didn't make {made.name}.")
    return made


def needs_microsofts_compiler(flags) -> bool:
    """A bridge built against a C++ library made by Microsoft's compiler (it says /MD, that library's runtime)."""
    return "/MD" in flags


@cache
def _zig_version() -> str:
    from ..backend.web import zig
    return subprocess.run([*zig(), "version"], capture_output=True, text=True).stdout.strip()


def _link_flags_for_zig(link_flags) -> list[str]:
    """Microsoft's linker's settings (kernel32.lib, /SUBSYSTEM:WINDOWS, /LIBPATH:...) in Zig's words."""
    made = []
    for flag in map(str, link_flags):
        upper = flag.upper()
        if upper.endswith(".LIB") and not ("/" in flag or "\\" in flag):
            made.append("-l" + flag[:-4])
        elif upper.endswith((".LIB", ".OBJ", ".A", ".O")):
            made.append(flag)
        elif upper == "/SUBSYSTEM:WINDOWS":
            made.append("-Wl,--subsystem,windows")
        elif upper == "/SUBSYSTEM:CONSOLE":
            made.append("-Wl,--subsystem,console")
        elif upper.startswith("/LIBPATH:"):
            made.append("-L" + flag[len("/LIBPATH:"):])
        else:
            raise BuildError(f"Alankar doesn't know how to give Zig's linker the setting {flag} (a mistake in "
                             f"Alankar: please report it).")
    return made


def _compile_with_zig(source: Path, flags, output_suffix, extra_inputs, link_flags, fingerprint_extra,
                      named) -> Path:
    from ..backend.zig_windows import (COMMON, WINDOWS_OWN, WINDOWS_RUNTIME, gnu_flags, windows_c_functions,
                                       windows_runtime_object, zig)
    cplusplus = source.suffix.lower() in (".cpp", ".cc", ".cxx")
    library = "/LD" in flags
    flags = [f for f in flags if f != "/LD"]
    fingerprint = hashlib.sha256()
    for part in (source.read_bytes(), b"zig " + _zig_version().encode() + "\0".join(COMMON).encode(),
                 "\0".join(flags).encode(), "\0".join(map(str, extra_inputs)).encode(),
                 "\0".join(link_flags).encode(), fingerprint_extra.encode(),
                 # (a library or program is linked with Windows' own C functions and windows_runtime.c: built again
                 # if either changes)
                 b"" if output_suffix == ".obj" else "\0".join(WINDOWS_OWN).encode() + WINDOWS_RUNTIME.read_bytes()):
        fingerprint.update(part)
        fingerprint.update(b"\1")
    # (a C++ object is named .cpp.obj: the program is then linked with Zig's C++ library too)
    suffix = ".cpp.obj" if cplusplus and output_suffix == ".obj" else output_suffix
    made = cache_folder() / "zig" / f"{source.stem}-{fingerprint.hexdigest()[:16]}{suffix}"
    if named:
        made = made.parent / made.name[:-len(suffix)] / named
    made.parent.mkdir(parents=True, exist_ok=True)
    if made.exists():
        return made
    work = Path(tempfile.mkdtemp(prefix=f"{source.stem}.building-", dir=made.parent))  # (each build its own)
    try:
        output = work / made.name
        if output_suffix == ".obj":
            command = [*zig(), "c++" if cplusplus else "cc", *COMMON, *gnu_flags(flags), "-c", str(source),
                       "-o", str(output)]
        else:
            unicode_start = output_suffix == ".exe" and "wWinMain" in source.read_text(encoding="utf-8",
                                                                                       errors="replace")
            command = [*zig(), "c++" if cplusplus else "cc", *COMMON, *gnu_flags(flags),
                       *(["-municode"] if unicode_start else []),   # (it starts at wWinMain)
                       *(["-shared", f"-Wl,--out-implib,{output.with_suffix('.lib')}"] if library else []),
                       str(source), *map(str, extra_inputs), *_link_flags_for_zig(link_flags),
                       str(windows_runtime_object()), str(windows_c_functions()), "-s", "-o", str(output)]
        done = subprocess.run(command, capture_output=True, text=True, cwd=work)
        if done.returncode != 0:
            raise BuildError(f"Zig's compiler couldn't build Alankar's {source.name}:\n"
                             f"{done.stdout}{done.stderr}".strip())
        if library and output.with_suffix(".lib").exists():   # (what a program links with, beside the .dll)
            os.replace(output.with_suffix(".lib"), made.with_suffix(".lib"))
        os.replace(output, made)
    finally:
        for piece in work.iterdir():
            piece.unlink()
        work.rmdir()
    return made

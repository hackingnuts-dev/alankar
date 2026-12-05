"""Programs for Linux (x86-64): what one built with 'alankar build for linux' (or any build on Linux) stands on.

    windows_api.c   the few Windows functions Alankar's runtime calls, written for Linux (see the file)

A program for Linux is the same LLVM IR as for Windows, made for x86_64-linux-musl. Zig's C compiler (the pip
package ziglang, which 'build for web' and 'build for bare metal' already use) compiles windows_api.c once, into
Alankar's cache, and links the program with it and musl, statically: the program is one file that runs on any
x86-64 Linux (kernel 3.2 or newer), with nothing installed. That works the same from Windows (cross-compiling)
and from Linux.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
SOURCES = ["windows_api.c"]
TRIPLE = "x86_64-unknown-linux-musl"
ZIG_TARGET = "x86_64-linux-musl"
FLAGS = ["-target", ZIG_TARGET, "-std=c11", "-O2", "-Wall", "-Wextra", "-fno-sanitize=all"]
LINK_FLAGS = ["-target", ZIG_TARGET, "-static", "-s"]  # (-s: no symbols for a debugger, as on Windows)


def zig() -> list[str]:
    from ...backend.web import zig as zig_command
    return zig_command()


def _fingerprint() -> str:
    made = hashlib.sha256()
    for name in SOURCES:
        made.update(name.encode() + b"\0" + (HERE / name).read_bytes() + b"\1")
    made.update("\0".join(FLAGS).encode())
    try:
        import ziglang
        made.update(str(Path(ziglang.__file__).parent).encode())
    except ImportError:
        pass
    return made.hexdigest()[:16]


def runtime_objects() -> list[Path]:
    """windows_api.c, compiled (once, then kept in Alankar's cache)."""
    from ..build import cache_folder
    folder = cache_folder() / f"linux-{_fingerprint()}"
    made = [folder / (Path(name).stem + ".o") for name in SOURCES]
    if all(piece.exists() for piece in made):
        return made
    work = Path(tempfile.mkdtemp(prefix=f"{folder.name}.building-", dir=folder.parent))  # (builds at once: each its own)
    for name, piece in zip(SOURCES, made):
        done = subprocess.run([*zig(), "cc", *FLAGS, "-c", str(HERE / name), "-o", str(work / piece.name)],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise BuildError(f"Zig's C compiler couldn't build Alankar's {name} for Linux:\n"
                             f"{done.stdout}{done.stderr}".strip())
    folder.mkdir(exist_ok=True)
    for piece in made:
        os.replace(work / piece.name, piece)
    for piece in work.iterdir():
        piece.unlink()
    work.rmdir()
    return made


MSVC_NAMES = HERE / "msvc_names.h"  # (Microsoft's names for standard functions, which the bridges were written with)
_COMMON = ["-target", ZIG_TARGET, "-O2", "-fno-sanitize=all", "-D_GNU_SOURCE", "-include", str(MSVC_NAMES)]
BRIDGE_C_FLAGS = [*_COMMON, "-std=gnu11"]
BRIDGE_CPP_FLAGS = [*_COMMON, "-std=c++17"]


def compile_bridge(source: Path, flags: list | tuple = (), parts: list | tuple = (), extra: str = "") -> Path:
    """A pillar's bridge (C, or C++ for a .cpp), compiled for Linux by Zig once, then kept in Alankar's cache,
    named by a fingerprint of everything that went into it: the source, the files it includes (parts), the
    settings and Zig itself. A C++ one is named NAME.cpp.o, so the program is linked with Zig's libc++."""
    from ..build import cache_folder
    source = Path(source).resolve()
    cplusplus = source.suffix == ".cpp"
    every_flag = [*(BRIDGE_CPP_FLAGS if cplusplus else BRIDGE_C_FLAGS), *map(str, flags)]
    made = hashlib.sha256()
    for piece in (source, MSVC_NAMES, *map(Path, parts)):
        made.update(piece.name.encode() + b"\0" + piece.read_bytes() + b"\1")
    made.update(("\0".join(every_flag) + "\1" + extra + "\1" + _fingerprint()).encode())
    folder = cache_folder() / "linux-bridges"
    folder.mkdir(parents=True, exist_ok=True)
    result = folder / f"{source.stem}-{made.hexdigest()[:16]}{'.cpp' if cplusplus else ''}.o"
    if result.exists():
        return result
    work = Path(tempfile.mkdtemp(prefix=f"{source.stem}.building-", dir=folder))  # (builds at once: each its own)
    try:
        done = subprocess.run([*zig(), "c++" if cplusplus else "cc", *every_flag, "-c", str(source), "-o",
                               str(work / result.name)], capture_output=True, text=True)
        if done.returncode != 0:
            raise BuildError(f"Zig's compiler couldn't build Alankar's {source.name} for Linux:\n"
                             f"{done.stdout}{done.stderr}".strip())
        os.replace(work / result.name, result)
    finally:
        for piece in work.iterdir():
            piece.unlink()
        work.rmdir()
    return result


def link(program_object: Path, exe: Path, extra: list | tuple = ()) -> None:
    """Join the program with windows_api.c, its pillars' bridges and musl into one Linux program (with Zig's
    libc++ too, when a bridge is C++)."""
    cplusplus = any(str(piece).endswith(".cpp.o") for piece in extra)
    done = subprocess.run([*zig(), "c++" if cplusplus else "cc", *LINK_FLAGS, "-o", str(exe), str(program_object),
                           *map(str, runtime_objects()), *map(str, extra)], capture_output=True, text=True)
    if done.returncode != 0:
        missing = sorted(set(re.findall(r"undefined symbol: (\S+)", done.stdout + done.stderr)))
        if missing:
            raise BuildError("This program needs something Alankar doesn't have on Linux yet: " + ", ".join(missing)
                             + ". Please report this: the compiler should have said which sentence needs it.")
        raise BuildError(f"Linking for Linux failed:\n{done.stdout}{done.stderr}".strip())
    try:
        exe.chmod(0o755)  # (on Linux: so it can be run; on Windows, nothing)
    except OSError:
        pass

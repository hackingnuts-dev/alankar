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


def link(program_object: Path, exe: Path, extra: list | tuple = ()) -> None:
    """Join the program with windows_api.c and musl into one Linux program."""
    done = subprocess.run([*zig(), "cc", *LINK_FLAGS, "-o", str(exe), str(program_object),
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

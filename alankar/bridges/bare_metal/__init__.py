"""Alankar OS's kernel: what a program built for bare metal stands on (alankar/backend/bare_metal.py builds it).

    efi.h      the parts of the UEFI specification the kernel uses (and none that write to disks or boot settings)
    kernel.c   starting, the screen, the keyboard, the clock, stopping with a problem and ending
    memory.c   the memory manager
    libc.c     the few C library functions the runtime's helpers use, Alankar's own
    maths.c    the maths functions, from the processor's own x87 instructions

They are compiled with Zig's C compiler (the pip package ziglang, which 'build for web' already uses) for a UEFI
program, once, into Alankar's cache, and joined with a program by Zig's copy of LLVM's linker (lld-link) into a
UEFI program (a PE file the firmware starts). Nothing else is joined in: no C library, no Windows, nothing
downloaded.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
SOURCES = ["kernel.c", "memory.c", "tasks.c", "libc.c", "maths.c"]
HEADERS = ["efi.h", "kernel.h"]
# freestanding: no C library; no stack protector or sanitizer (they call into a C library); and the processor's
# x87 and SSE units are left as the firmware set them up (UEFI allows both)
FLAGS = ["-target", "x86_64-uefi-msvc", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
         "-fno-sanitize=all", "-fno-stack-check", "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter"]
LINK_FLAGS = ["-subsystem:efi_application", "-entry:efi_main", "-nodefaultlib", "-machine:x64",
              "-fixed:no", "-dynamicbase"]  # (with relocations: the firmware may put it anywhere in memory)


def zig() -> list[str]:
    from ...backend.web import zig as zig_command
    return zig_command()


def _fingerprint() -> str:
    made = hashlib.sha256()
    for name in SOURCES + HEADERS:
        made.update(name.encode() + b"\0" + (HERE / name).read_bytes() + b"\1")
    made.update("\0".join(FLAGS).encode())
    try:
        import ziglang
        made.update(str(Path(ziglang.__file__).parent).encode())
    except ImportError:
        pass
    return made.hexdigest()[:16]


def kernel_objects() -> list[Path]:
    """The kernel, compiled (once, then kept in Alankar's cache)."""
    from ..build import cache_folder
    folder = cache_folder() / f"alankar-os-{_fingerprint()}"
    made = [folder / (Path(name).stem + ".obj") for name in SOURCES]
    if all(piece.exists() for piece in made):
        return made
    work = folder.with_suffix(".building")
    work.mkdir(parents=True, exist_ok=True)
    for name, piece in zip(SOURCES, made):
        done = subprocess.run([*zig(), "cc", *FLAGS, "-c", str(HERE / name), "-o", str(work / piece.name)],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise BuildError(f"Zig's C compiler couldn't build Alankar OS's {name}:\n{done.stdout}{done.stderr}".strip())
    folder.mkdir(exist_ok=True)
    for piece in made:
        os.replace(work / piece.name, piece)
    work.rmdir()
    return made


def link(program_object: Path, efi: Path) -> None:
    """Join the program with the kernel into a UEFI program. A function the program needs that the kernel doesn't
    have is a mistake that says which (the checker should have said so first, in plain words, by its line)."""
    done = subprocess.run([*zig(), "lld-link", *LINK_FLAGS, f"-out:{efi}", str(program_object),
                           *map(str, kernel_objects())], capture_output=True, text=True)
    if done.returncode != 0:
        import re
        missing = sorted(set(re.findall(r"undefined symbol: (\S+)", done.stdout + done.stderr)))
        if missing:
            raise BuildError("Alankar OS's kernel doesn't have what this program needs: " + ", ".join(missing)
                             + ". Please report this: the compiler should have said which sentence needs it.")
        raise BuildError(f"Linking for bare metal failed:\n{done.stdout}{done.stderr}".strip())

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
    program looks for), kept in a folder named by the fingerprint instead."""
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

"""The graphics and games pillar's bridge to raylib: windows, drawing, pictures, text, sound and music, and the
keyboard, mouse and controllers.

    games_bridge.c   the bridge itself, built once into games_bridge.obj: every game sentence is one plain C
                     function (alkg_...) that calls raylib, and a sprite is an ordinary Alankar record whose
                     fields the bridge reads and changes in place (see pillar.py: SPRITE)

raylib is built from its source (pinned in alankar/toolchain/games.toml; 'alankar install games' gets it) with the
C library built in (/MT), like every Alankar program, so it links straight into the program: a game is one .exe,
with nothing to install beside it. A program that makes a game window links with games_bridge.obj, raylib and
Windows' winmm (raylib's timer).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "games_bridge.c"

# raylib's own source files (src/): together they are all of raylib. rglfw.c is GLFW, the window and input layer.
RAYLIB_SOURCES = ("rcore.c", "rshapes.c", "rtextures.c", "rtext.c", "rmodels.c", "raudio.c", "rglfw.c")
RAYLIB_FLAGS = ["/O2", "/MT", "/DPLATFORM_DESKTOP", "/DGRAPHICS_API_OPENGL_33", "/D_CRT_SECURE_NO_WARNINGS",
                "/DSUPPORT_FILEFORMAT_JPG=1",  # (off in raylib's own config.h; games use JPEG pictures too)
                "/W0", "/GS-", "/Gy"]
BRIDGE_FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-"]
SYSTEM_LIBRARIES = ["winmm.lib"]  # (user32, gdi32, shell32 and kernel32 are linked into every program already)


class RaylibMissing(BuildError):
    pass


def raylib_source() -> Path:
    from ...tools.install import raylib_folder, raylib_installed
    if not raylib_installed():
        raise RaylibMissing("This program makes a game window, and games are built on raylib, which isn't "
                            "installed yet. Run 'alankar install games' (it says how big the download is and asks "
                            "first).")
    return raylib_folder() / "src"


def _fingerprint(*parts: str) -> str:
    made = hashlib.sha256()
    for part in parts:
        made.update(part.encode())
        made.update(b"\1")
    return made.hexdigest()[:16]


def raylib_library() -> Path:
    """raylib, built once from its source into one static library (kept in the cache, built again only if the
    source, the compiler or the settings change)."""
    from ...backend.msvc_linker import msvc_environment
    from ..build import cache_folder
    from ...tools.install import games_pinned
    source = raylib_source()
    cl, env = msvc_environment()
    made = cache_folder() / (f"raylib-{games_pinned()['raylib']['version']}-"
                             f"{_fingerprint(str(source), str(cl), *RAYLIB_FLAGS, games_pinned()['raylib']['sha256'])}"
                             ".lib")
    if made.exists():
        return made
    work = made.with_suffix(".building")
    work.mkdir(exist_ok=True)

    def compile_one(name: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(cl), "/nologo", "/c", *RAYLIB_FLAGS, f"/I{source}",
                               f"/I{source / 'external' / 'glfw' / 'include'}", str(source / name),
                               f"/Fo:{work / Path(name).with_suffix('.obj')}"],
                              capture_output=True, text=True, env=env, cwd=work)

    with ThreadPoolExecutor(max_workers=min(len(RAYLIB_SOURCES), os.cpu_count() or 1)) as pool:
        for name, done in zip(RAYLIB_SOURCES, pool.map(compile_one, RAYLIB_SOURCES)):
            if done.returncode != 0:
                raise BuildError(f"Microsoft's compiler couldn't build raylib's {name}:\n"
                                 f"{done.stdout}{done.stderr}".strip())
    lib = cl.parent / "lib.exe"
    objects = [str(work / Path(name).with_suffix(".obj")) for name in RAYLIB_SOURCES]
    done = subprocess.run([str(lib), "/nologo", f"/OUT:{work / made.name}", *objects], capture_output=True,
                          text=True, env=env, cwd=work)
    if done.returncode != 0:
        raise BuildError(f"Microsoft's librarian couldn't put raylib together:\n{done.stdout}{done.stderr}".strip())
    os.replace(work / made.name, made)
    for piece in work.iterdir():
        piece.unlink()
    work.rmdir()
    return made


def bridge_object() -> Path:
    """games_bridge.obj, built (once) from games_bridge.c against raylib's header."""
    from ..build import compile_once
    source = raylib_source()
    return compile_once(BRIDGE, [*BRIDGE_FLAGS, f"/I{source}"],
                        fingerprint_extra=(source / "raylib.h").read_text(encoding="utf-8", errors="replace"))


def link_inputs() -> list:
    """What a program that makes a game window is linked with."""
    return [bridge_object(), raylib_library(), *SYSTEM_LIBRARIES]

"""The media pillar's bridge to FFmpeg: video and sound in nearly every format, read and decoded by FFmpeg, shown
and played through the graphics and games pillar (raylib).

    media_bridge.c   the bridge itself, built once into media_bridge.obj, against FFmpeg's and raylib's headers

FFmpeg is the LGPL build, as shared libraries (pinned in alankar/toolchain/media.toml; 'alankar install media'
gets it). A program that uses video or sound through FFmpeg is linked with its import libraries, and its DLLs are
put next to the program when it is built (as hard links where the disk allows: no copying).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "media_bridge.c"
BRIDGE_FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-"]


class FfmpegMissing(BuildError):
    pass


def ffmpeg() -> Path:
    from ...tools.install import ffmpeg_folder, ffmpeg_installed
    if not ffmpeg_installed():
        raise FfmpegMissing("This program uses video or sound through FFmpeg, which isn't installed yet. Run "
                            "'alankar install media' (it says how big the download is and asks first).")
    return ffmpeg_folder()


def bridge_object() -> Path:
    """media_bridge.obj, built (once) from media_bridge.c against FFmpeg's and raylib's headers."""
    from ..build import compile_once
    from ..games import raylib_source
    folder, source = ffmpeg(), raylib_source()
    return compile_once(BRIDGE, [*BRIDGE_FLAGS, f"/I{folder / 'include'}", f"/I{source}"],
                        fingerprint_extra=(folder / "include" / "libavutil" / "ffversion.h").read_text()
                        + (source / "raylib.h").read_text(encoding="utf-8", errors="replace"))


def libraries() -> list[str]:
    from ...tools.install import media_pinned
    return media_pinned()["ffmpeg"]["libraries"]


def link_inputs() -> list:
    """What a program that uses the media pillar is linked with (beside the games pillar's)."""
    folder = ffmpeg()
    return [bridge_object(), *(folder / "lib" / f"{name}.lib" for name in libraries())]


def dlls() -> list[Path]:
    """FFmpeg's DLLs a program needs: the five it links to (avcodec-62.dll, ...)."""
    folder = ffmpeg() / "bin"
    found = []
    for name in libraries():
        matches = sorted(folder.glob(f"{name}-*.dll"))
        if not matches:
            raise BuildError(f"FFmpeg's {name} DLL isn't in {folder}: run 'alankar install media' again.")
        found.append(matches[0])
    return found


def place_libraries(exe: Path) -> list[Path]:
    """FFmpeg's DLLs next to the program: as hard links where the disk allows it, otherwise as copies; ones already
    there and unchanged are left alone."""
    placed = []
    for library in dlls():
        there = exe.parent / library.name
        if there.exists():
            if there.stat().st_size == library.stat().st_size:
                placed.append(there)
                continue
            there.unlink()
        try:
            os.link(library, there)
        except OSError:
            shutil.copy2(library, there)
        placed.append(there)
    return placed

"""The maps and location pillar's bridge (maps.c): places, distances over the globe, routes by road, GPX and GeoJSON
files, and maps drawn in a window or saved as pictures. Only Windows is used (GDI to draw, WIC to save PNG
pictures; on Linux, cairo draws and saves them, in GTK 4's windows); nothing here uses the network.

Finding a place by name, finding a route, and the land, lakes and borders drawn under a map need the map data: a
folder made by 'alankar install maps' (alankar/bridges/maps/data.py), put next to every program that needs it as
map-data (as hard links where the disk allows: no copying). It says what its roads are ("major roads") and how to
credit it, so programs never name the data, and more detailed data can take its place later.

ALANKAR_MAP_DATA chooses another folder in the same form (the tests' small sample, say).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
SOURCE = HERE / "maps.c"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/utf-8", "/fp:precise", "/we4013", "/we4047",
         "/we4024"]
SYSTEM_LIBRARIES = ["user32.lib", "gdi32.lib", "ole32.lib", "windowscodecs.lib"]
DATA_FOLDER = "map-data"
DATA_FILES = ("about.txt", "places.txt", "roads.bin", "shapes.bin", "LICENCE.txt")


class MapDataMissing(BuildError):
    pillar = "maps"   # (what 'alankar install' gets it with: offered when a program needs it)


NOT_INSTALLED = ("This program finds places by name or routes by road, which needs the map data, and it isn't "
                 "installed yet. Run 'alankar install maps' (it says how big the download is and what its licence "
                 "is, and asks first).")


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(SOURCE, FLAGS)


def link_inputs(needs_data: bool = False) -> list:
    """What a program that uses the pillar is linked with (and, if it can't work without the map data, a check that
    it is there, before anything is built)."""
    if needs_data and data_folder() is None:
        raise MapDataMissing(NOT_INSTALLED)
    return [bridge_object(), *SYSTEM_LIBRARIES]


def linux_system_modules(sentences) -> list[str]:
    """Linux's own libraries (pkg-config's names) a program's maps need: cairo to draw a map as a picture, GTK 4 (and
    cairo with it) to show one in a window; none for places, distances, routes and their files."""
    from .pillar import draws, shows
    return ["gtk4", "cairo"] if shows(sentences) else ["cairo"] if draws(sentences) else []


def linux_inputs(needs_data: bool = False, sentences=()) -> list:
    """maps.c built for Linux by Zig: with cairo (for glibc) if the program draws maps as pictures, and GTK 4 if it
    shows them in a window; otherwise on its own (for musl, one static program)."""
    if needs_data and data_folder() is None:
        raise MapDataMissing(NOT_INSTALLED)
    from ..linux import compile_bridge
    if not linux_system_modules(sentences):
        return [compile_bridge(SOURCE)]
    return [linux_draw_object()]


def linux_draw_object() -> Path:
    """maps.c for a program that draws maps: the whole of it, the window too. GTK 4 is loaded only when a map is
    first shown in one (alankar/bridges/linux/lazy.py), and one build serves every program that draws, so a release
    has it prebuilt."""
    from ..linux import compile_bridge
    return compile_bridge(SOURCE, flags=LINUX_DRAW_FLAGS, modules=LINUX_DRAW_MODULES,
                          what="maps drawn (cairo) or shown in a window (GTK 4)")


LINUX_DRAW_FLAGS = ["-DALANKAR_MAPS_DRAW", "-DALANKAR_MAPS_WINDOW"]
LINUX_DRAW_MODULES = ["gtk4", "cairo"]


def data_folder() -> Path | None:
    """The map data a program is built with: ALANKAR_MAP_DATA's folder, or what 'alankar install maps' made; None if
    there is neither."""
    chosen = os.environ.get("ALANKAR_MAP_DATA")
    if chosen:
        return Path(chosen) if (Path(chosen) / "about.txt").exists() else None
    from ...tools.install import maps_folder, maps_installed
    return maps_folder() if maps_installed() else None


def _place(source: Path, there: Path) -> None:
    """One file at there: a hard link where the disk allows it, otherwise a copy."""
    if there.exists():
        if there.stat().st_size == source.stat().st_size and there.stat().st_mtime >= source.stat().st_mtime:
            return
        there.unlink()
    try:
        os.link(source, there)
    except OSError:
        shutil.copy2(source, there)


def place_files(exe: Path, needed: bool) -> None:
    """map-data next to the program. needed: the program finds places by name or finds routes, so it can't work
    without it (otherwise a map is drawn without land and borders when there is none)."""
    found = data_folder()
    if found is None:
        if needed:
            raise MapDataMissing(NOT_INSTALLED)
        return
    folder = exe.parent / DATA_FOLDER
    folder.mkdir(exist_ok=True)
    for name in DATA_FILES:
        if (found / name).exists():
            _place(found / name, folder / name)

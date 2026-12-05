"""The maps and location pillar's bridge (maps.c): places, distances over the globe, routes by road, GPX and GeoJSON
files, and maps drawn in a window or saved as pictures. Only Windows is used (GDI to draw, WIC to save PNG
pictures); nothing here uses the network.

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
    pass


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


def linux_inputs(needs_data: bool = False) -> list:
    """maps.c built for Linux by Zig: everything but drawing (still Windows only: alankar/platforms.py)."""
    if needs_data and data_folder() is None:
        raise MapDataMissing(NOT_INSTALLED)
    from ..linux import compile_bridge
    return [compile_bridge(SOURCE)]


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

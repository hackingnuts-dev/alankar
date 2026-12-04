"""The healthcare pillar's bridge: heart signals (ECGs) and their beats, for learning and prototypes. It is an
educational tool, not a medical device.

    healthcare.h          what the two files below share
    healthcare_bridge.c   reading heart signals (WFDB and EDF), finding beats, the heart rate and irregular beats;
                          built once into healthcare_bridge.obj, and it needs only Windows
    healthcare_view.c     'show ecg in a window' (the trace, live) and 'save ecg to "trace.png"', drawn with raylib
                          (the games pillar's: 'alankar install games'); linked only into programs that use them
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
BRIDGE = HERE / "healthcare_bridge.c"
VIEW = HERE / "healthcare_view.c"
HEADER = HERE / "healthcare.h"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise", f"/I{HERE}"]


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(BRIDGE, FLAGS, fingerprint_extra=HEADER.read_text(encoding="utf-8"))


def view_object() -> Path:
    from ..build import compile_once
    from ..games import raylib_source
    source = raylib_source()
    return compile_once(VIEW, [*FLAGS, f"/I{source}"], fingerprint_extra=HEADER.read_text(encoding="utf-8")
                        + (source / "raylib.h").read_text(encoding="utf-8"))


def link_inputs(draws: bool = False) -> list:
    """What a program that uses the pillar is linked with (and raylib, if it shows a window or saves a picture)."""
    found = [bridge_object()]
    if draws:
        from ..games import SYSTEM_LIBRARIES, raylib_library
        found += [view_object(), raylib_library(), *SYSTEM_LIBRARIES]
    return found


NOTICE_FOLDER = "data-notices"


DATA_FILES = (".hea", ".dat", ".atr", ".edf", ".dcm")


def place_notices(program, exe: Path) -> list[Path]:
    """The licences of the data a program reads go with it. Each folder that holds heart signals (or scans) and a
    NOTICE.txt (as examples/heart/mitdb does), whether it is named in quotes in the program or is in the program's
    own folder or the folders inside it (two deep), has that and its LICENSE files put in data-notices/FOLDER beside
    the program."""
    import shutil
    from ...reader.tree import TextLiteral
    from .pillar import health_nodes
    folder = Path(program.folder) if getattr(program, "folder", None) else Path.cwd()
    folders = set()
    for node in health_nodes(program.sentences):
        if getattr(node, "op", None) == "load" and node.values and isinstance(node.values[0], TextLiteral):
            folders.add((folder / node.values[0].value).resolve().parent)
    for notice in [*folder.glob("NOTICE.txt"), *folder.glob("*/NOTICE.txt"), *folder.glob("*/*/NOTICE.txt")]:
        if any(f.suffix.lower() in DATA_FILES for f in notice.parent.iterdir()):
            folders.add(notice.parent.resolve())
    placed = []
    for data in sorted(folders):
        notice = data / "NOTICE.txt"
        if not notice.is_file():
            continue
        there = exe.parent / NOTICE_FOLDER / data.name
        there.mkdir(parents=True, exist_ok=True)
        for source in [notice, *sorted(data.glob("LICENSE*"))]:
            shutil.copy2(source, there / source.name)
            placed.append(there / source.name)
    return placed

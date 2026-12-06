"""The healthcare pillar's bridge: heart signals (ECGs) and their beats, for learning and prototypes. It is an
educational tool, not a medical device.

    healthcare.h          what the two files below share
    healthcare_bridge.c   reading heart signals (WFDB and EDF), finding beats, the heart rate and irregular beats;
                          built once into healthcare_bridge.obj, and it needs only Windows
    healthcare_view.c     'show ecg in a window' (the trace, live) and 'save ecg to "trace.png"', drawn with raylib
                          (the games pillar's: 'alankar install games'); linked only into programs that use them
    healthcare_scan.h/.c  medical scans: DICOM series read, contrast, values, distances, marks, a made up scan
    healthcare_sample.c   'the sample scan': the TAM-ARa phantom CT, asked for, downloaded, checked and cached
    healthcare_scan_view.c  'show scan in a window' (the viewer, with its About box) and 'save slice ... to'
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
BRIDGE = HERE / "healthcare_bridge.c"
VIEW = HERE / "healthcare_view.c"
HEADER = HERE / "healthcare.h"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise", f"/I{HERE}"]


SCAN = HERE / "healthcare_scan.c"
SAMPLE = HERE / "healthcare_sample.c"
SCAN_VIEW = HERE / "healthcare_scan_view.c"
SCAN_HEADER = HERE / "healthcare_scan.h"
SCAN_LIBRARIES = ["urlmon.lib", "bcrypt.lib"]  # (the sample's download, and its MD5 and SHA-256)


def _headers() -> str:
    return HEADER.read_text(encoding="utf-8") + SCAN_HEADER.read_text(encoding="utf-8")


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(BRIDGE, FLAGS, fingerprint_extra=_headers())


def scan_objects() -> list[Path]:
    from ..build import compile_once
    return [compile_once(source, FLAGS, fingerprint_extra=_headers()) for source in (SCAN, SAMPLE)]


def view_object(source_file: Path = VIEW) -> Path:
    from ..build import compile_once
    from ..games import raylib_source
    source = raylib_source()
    return compile_once(source_file, [*FLAGS, f"/I{source}"], fingerprint_extra=_headers()
                        + (source / "raylib.h").read_text(encoding="utf-8"))


def link_inputs(draws: bool = False, scans: bool = False) -> list:
    """What a program that uses the pillar is linked with: the heart signals' bridge, the scans' if it uses them,
    and raylib if it shows a window or saves a picture."""
    found = [bridge_object()]
    if scans:
        found += [*scan_objects(), *SCAN_LIBRARIES]
    if draws:
        from ..games import SYSTEM_LIBRARIES, raylib_library
        found += [view_object(VIEW), view_object(SCAN_VIEW), raylib_library(), *SYSTEM_LIBRARIES]
        if not scans:
            found += [*scan_objects(), *SCAN_LIBRARIES]  # (the scan viewer's own needs)
    return found


def linux_inputs(scans: bool = False, sample: bool = False, draws: bool = False) -> list:
    """The heart signals' bridge (and the scans', if it uses them), built for Linux by Zig, and the sample scan's
    download (over Alankar's own HTTPS client, which alankar/bridges/internet links in; checked with Mbed TLS's MD5
    and SHA-256). Showing them in a window and saving them as pictures (draws): the two views, against raylib's
    headers (the program is then linked with raylib for Linux, games.linux_libraries)."""
    from ..linux import compile_bridge
    found = [compile_bridge(source, flags=[f"-I{HERE}"], parts=[HEADER, SCAN_HEADER])
             for source in ((BRIDGE, SCAN) if scans or draws else (BRIDGE,))]  # (the scan viewer needs the scans')
    if draws:
        from ..games import linux_raylib_header_parts, raylib_source
        found += [compile_bridge(view, flags=[f"-I{HERE}", f"-I{raylib_source()}"],
                                 parts=[HEADER, SCAN_HEADER, *linux_raylib_header_parts()])
                  for view in (VIEW, SCAN_VIEW)]
    if sample:
        from ...tools.install import mbedtls_flags
        from ..internet import HERE as INTERNET, mbedtls
        include = mbedtls() / "include"
        found.append(compile_bridge(SAMPLE, flags=[f"-I{HERE}", *mbedtls_flags(), f"-I{include}"],
                                    parts=[HEADER, SCAN_HEADER, INTERNET / "net.h", INTERNET / "http_answer.h",
                                           INTERNET / "alankar_mbedtls.h", include / "mbedtls" / "build_info.h"]))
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

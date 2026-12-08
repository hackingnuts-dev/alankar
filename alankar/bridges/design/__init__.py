"""The design and 3D pillar's bridge to OpenCASCADE (OCCT): exact solid shapes, joined, cut, rounded, moved,
measured, checked for printing and saved as STL, 3MF and STEP; and a window to look at them in.

    design_bridge.cpp   the bridge itself, built once into alankar_design.dll: every operation is a plain C
                        function with the shape of a bridge call (as the AI pillar's are)
    design_view.c       the window a shape is shown in, drawn with raylib (the graphics and games pillar's), built
                        into the program

OCCT is built from its pinned source ('alankar install design'; alankar/toolchain/design.toml) into DLLs, with the C
library as a DLL (/MD); the bridge is built the same way. Its functions are plain C, so the program (which has its
own copy of the C library) never shares memory with it. 'alankar build' puts alankar_design.dll next to the program,
with only the OCCT DLLs it needs and Microsoft's C++ runtime (allowed to be copied with a program), so the program
runs on a computer with nothing installed. A Windows release comes with all of these built (prebuilt_folder, and
Microsoft's runtime in bridges/prebuilt/msvc-runtime-<version>), so a person's computer needs no Build Tools.

On Linux, OCCT and the bridge are built by Zig into shared libraries instead (libalankar_design.so): see linux.py.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "design_bridge.cpp"
VIEW = HERE / "design_view.c"
FLAGS = ["/O2", "/MD", "/EHsc", "/std:c++17", "/W3", "/wd4996", "/D_CRT_SECURE_NO_WARNINGS", "/DNOMINMAX",
         "/DWIN32_LEAN_AND_MEAN"]
VIEW_FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-"]


class OcctMissing(BuildError):
    pillar = "design"   # (what 'alankar install' gets it with: offered when a program needs it)


def occt() -> Path:
    from ...tools.install import occt_folder, occt_installed
    if not occt_installed():
        raise OcctMissing("This program makes shapes, and the design and 3D pillar is built on OpenCASCADE, which "
                          "isn't installed yet. Run 'alankar install design' (it says how big the download is and "
                          "asks first).")
    return occt_folder()


def _stamp() -> str:
    """What the bridge is built against (so a new OCCT builds it again)."""
    folder = occt()
    marker = folder / ".alankar-installed"
    return str(folder) + (marker.read_text() if marker.exists() else "")


OCCT_LICENCES = ("LICENSE_LGPL_21.txt", "OCCT_LGPL_EXCEPTION.txt")


def prebuilt_folder() -> Path:
    """Where a Windows release keeps the pillar built (in alankar/bridges/prebuilt): alankar_design.dll and its .lib,
    exactly the OCCT DLLs it needs, and OCCT's licence; named by what it is built from (no folder is in it, so every
    computer finds it). With it, a person's computer needs no Build Tools and builds nothing."""
    from ..build import PREBUILT
    from ...tools.install import _occt_stamp, design_pinned
    occt_pin = design_pinned()["occt"]
    made = hashlib.sha256()
    for part in (BRIDGE.read_bytes(), "\0".join([*FLAGS, *occt_pin["link"]]).encode(), _occt_stamp().encode()):
        made.update(part + b"\1")
    return PREBUILT / f"design-occt-{occt_pin['version']}-{made.hexdigest()[:16]}"


def shipped() -> bool:
    return (prebuilt_folder() / "alankar_design.dll").exists()


def bridge_library() -> Path:
    """alankar_design.dll: a release's prebuilt copy, or else built (once) from design_bridge.cpp; its .lib, for
    linking a program, is next to it. (With ALANKAR_RECORD_PREBUILT set, the release builder's, it is also copied
    there, with the OCCT DLLs it needs and OCCT's licence.)"""
    from ..build import compile_once
    from ..linux import RECORD, in_a_release
    from ...tools.install import design_pinned
    recording = os.environ.get(RECORD)
    if shipped() and not recording:
        return prebuilt_folder() / "alankar_design.dll"
    if in_a_release() and not recording:
        raise BuildError(f"Alankar's bridge to OpenCASCADE should have come prebuilt with this release, and it isn't "
                         f"there ({prebuilt_folder().name}). Please report this; installing Alankar again may put "
                         f"it right.")
    folder = occt()
    libraries = [f"{name}.lib" for name in design_pinned()["occt"]["link"]]
    made = compile_once(BRIDGE, [*FLAGS, f"/I{folder / 'inc'}", "/LD"], ".dll",
                        link_flags=[f"/LIBPATH:{folder / 'lib'}", *libraries], fingerprint_extra=_stamp(),
                        named="alankar_design.dll")
    if recording:   # (the release builder keeps it: alankar/tools/release.py)
        from ..pe import needed
        kept = Path(recording) / prebuilt_folder().name
        if kept.exists():
            shutil.rmtree(kept)
        kept.mkdir(parents=True)
        for part in [*needed(made, [folder / "bin"]), made.with_suffix(".lib")]:
            shutil.copy2(part, kept / part.name)
        for name in OCCT_LICENCES:
            shutil.copy2(folder / name, kept / name)
    return made


def view_object() -> Path:
    """design_view.obj: the window a shape is shown in, built (once) against raylib's header."""
    from ..build import compile_once
    from ..games import raylib_source
    source = raylib_source()
    return compile_once(VIEW, [*VIEW_FLAGS, f"/I{source}"],
                        fingerprint_extra=(source / "raylib.h").read_text(encoding="utf-8", errors="replace"))


def link_inputs(shows_a_window: bool, has_raylib: bool) -> list:
    """What a program that makes shapes is linked with: the bridge's import library, and for one that shows a
    shape in a window, the window and raylib (unless the program has raylib already, as a game)."""
    found: list = [bridge_library().with_suffix(".lib")]
    if shows_a_window:
        from ..games import SYSTEM_LIBRARIES, raylib_library
        found.append(view_object())
        if not has_raylib:
            found += [raylib_library(), *SYSTEM_LIBRARIES]
    return found


RUNTIME_PREFIX = "msvc-runtime-"


def runtime_folder() -> Path | None:
    """Microsoft's C++ runtime DLLs (msvcp140.dll, vcruntime140.dll, ...), which programs may carry with them: a
    Windows release's copy (alankar/bridges/prebuilt/msvc-runtime-<version>), or else the Build Tools' own
    (VC/Redist/MSVC/<version>/x64/Microsoft.VC143.CRT)."""
    from ..build import PREBUILT
    kept = sorted(PREBUILT.glob(RUNTIME_PREFIX + "*"), key=lambda p: p.name)
    if kept and (kept[-1] / "vcruntime140.dll").exists():
        return kept[-1]
    return build_tools_runtime()


def build_tools_runtime() -> Path | None:
    """The Build Tools' own copy of Microsoft's C++ runtime, for programs to carry with them (the newest)."""
    from ...backend.msvc_linker import _find_visual_studio
    try:
        redist = _find_visual_studio() / "VC" / "Redist" / "MSVC"
    except BuildError:
        return None
    found = sorted(redist.glob("*/x64/Microsoft.VC*.CRT"), key=lambda p: p.parts[-3])
    return found[-1] if found else None


def libraries() -> list[Path]:
    """alankar_design.dll, exactly the OCCT DLLs it needs, and the C++ runtime DLLs they need."""
    from ..pe import needed
    folders = [prebuilt_folder() if shipped() else occt() / "bin"]
    if (runtime := runtime_folder()) is not None:
        folders.append(runtime)
    return needed(bridge_library(), folders)


def place_libraries(exe: Path) -> list[Path]:
    """The libraries next to the program: as hard links where the disk allows it (no copying, no extra space),
    otherwise as copies; ones already there and unchanged are left alone."""
    placed = []
    for library in libraries():
        there = exe.parent / library.name
        if there.exists():
            if there.stat().st_size == library.stat().st_size and there.stat().st_mtime >= library.stat().st_mtime:
                placed.append(there)
                continue
            there.unlink()
        try:
            os.link(library, there)
        except OSError:
            shutil.copy2(library, there)
        placed.append(there)
    return placed

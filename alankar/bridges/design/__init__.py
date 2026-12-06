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
runs on a computer with nothing installed.

On Linux, OCCT and the bridge are built by Zig into shared libraries instead (libalankar_design.so): see linux.py.
"""

from __future__ import annotations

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
    pass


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


def bridge_library() -> Path:
    """alankar_design.dll, built (once) from design_bridge.cpp; its .lib, for linking a program, is next to it."""
    from ..build import compile_once
    from ...tools.install import design_pinned
    folder = occt()
    libraries = [f"{name}.lib" for name in design_pinned()["occt"]["link"]]
    return compile_once(BRIDGE, [*FLAGS, f"/I{folder / 'inc'}", "/LD"], ".dll",
                        link_flags=[f"/LIBPATH:{folder / 'lib'}", *libraries], fingerprint_extra=_stamp(),
                        named="alankar_design.dll")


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


def runtime_folder() -> Path | None:
    """Microsoft's C++ runtime DLLs (msvcp140.dll, vcruntime140.dll, ...), as the Build Tools have them for
    programs to carry with them (VC/Redist/MSVC/<version>/x64/Microsoft.VC143.CRT)."""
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
    folders = [occt() / "bin"]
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

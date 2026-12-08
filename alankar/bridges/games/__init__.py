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
    pillar = "games"   # (what 'alankar install' gets it with: offered when a program needs it)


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
    source, the compiler or the settings change): by Zig's clang, or Microsoft's compiler with
    ALANKAR_TOOLCHAIN=msvc."""
    from ...backend.zig_windows import use_msvc
    if not use_msvc():
        return _raylib_library_with_zig()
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


def _raylib_library_with_zig() -> Path:
    from ...backend.zig_windows import COMMON, gnu_flags, zig
    from ..build import _zig_version, cache_folder
    from ...tools.install import games_pinned
    source = raylib_source()
    made = cache_folder() / (f"raylib-{games_pinned()['raylib']['version']}-"
                             f"{_fingerprint(str(source), 'zig', _zig_version(), *COMMON, *RAYLIB_FLAGS, games_pinned()['raylib']['sha256'])}"
                             ".a")
    if made.exists():
        return made
    work = made.with_suffix(".building")
    work.mkdir(exist_ok=True)

    def compile_one(name: str) -> subprocess.CompletedProcess:
        return subprocess.run([*zig(), "cc", *COMMON, *gnu_flags(RAYLIB_FLAGS), f"-I{source}",
                               f"-I{source / 'external' / 'glfw' / 'include'}", "-c", str(source / name),
                               "-o", str(work / Path(name).with_suffix(".o"))],
                              capture_output=True, text=True, cwd=work)

    with ThreadPoolExecutor(max_workers=min(len(RAYLIB_SOURCES), os.cpu_count() or 1)) as pool:
        for name, done in zip(RAYLIB_SOURCES, pool.map(compile_one, RAYLIB_SOURCES)):
            if done.returncode != 0:
                raise BuildError(f"Zig's compiler couldn't build raylib's {name}:\n{done.stdout}{done.stderr}".strip())
    objects = [str(work / Path(name).with_suffix(".o")) for name in RAYLIB_SOURCES]
    done = subprocess.run([*zig(), "ar", "rcs", str(work / made.name), *objects], capture_output=True, text=True,
                          cwd=work)
    if done.returncode != 0:
        raise BuildError(f"Zig couldn't put raylib together:\n{done.stdout}{done.stderr}".strip())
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


# --- Linux: raylib built by Zig, for glibc, with GLFW's X11 and Wayland backends --------------------------------
#
# The same source (raylib_source), built once into ALANKAR_HOME/raylib/6.2-linux-gnu/lib/libraylib.a, and built
# again only when raylib's version (its tarball's SHA-256) or how it is built changes. A program that draws (a
# game, the robot simulator, heart signals and scans) is linked with it, so it is linked with glibc, dynamically:
# GLFW opens X11's other libraries, Wayland's, OpenGL (libGL or libEGL) and the sound system (PulseAudio or ALSA,
# through miniaudio) itself when the program runs, so the program needs only libX11 from the system to start.

LINUX_GLUE = HERE / "raylib_linux.c"  # (X11 chosen over Wayland where both are, and whether there is a desktop)
RAYLIB_LINUX_FLAGS = ["-O2", "-g0", "-fno-sanitize=all", "-w", "-D_GNU_SOURCE", "-DPLATFORM_DESKTOP_GLFW",
                      "-DGRAPHICS_API_OPENGL_33", "-DSUPPORT_FILEFORMAT_JPG=1", "-D_GLFW_X11"]
# what building raylib needs from the system: X11's headers (and Wayland's, when they are there)
RAYLIB_X11 = ["x11", "xrandr", "xinerama", "xcursor", "xi"]
RAYLIB_WAYLAND = ["wayland-client", "wayland-cursor", "wayland-egl", "xkbcommon"]
LINUX_SYSTEM = ["x11"]  # what a program that draws is linked with (pkg-config: compiler.linux_system_needs)


def raylib_linux_folder() -> Path:
    from ..build import alankar_home
    from ...tools.install import games_pinned
    return alankar_home() / "raylib" / (games_pinned()["raylib"]["version"] + "-linux-gnu")


def _with_wayland() -> bool:
    """Can GLFW's Wayland backend be built here (wayland-scanner, and Wayland's and xkbcommon's headers)?"""
    import shutil
    return shutil.which("wayland-scanner") is not None and all(
        subprocess.run(["pkg-config", "--exists", m]).returncode == 0 for m in RAYLIB_WAYLAND)


def _linux_stamp(wayland: bool) -> str:
    """What raylib for Linux was built from and how: when any of it changes, it is built again."""
    from ...tools.install import games_pinned
    from importlib.metadata import PackageNotFoundError, version
    from ..linux import bridge_target
    try:
        zig_version = version("ziglang")
    except PackageNotFoundError:
        zig_version = "?"
    return " ".join((games_pinned()["raylib"]["sha256"], _fingerprint(
        bridge_target(), zig_version, *RAYLIB_LINUX_FLAGS, str(wayland), LINUX_GLUE.read_text(encoding="utf-8"))))


def raylib_prebuilt_name() -> str:
    """The name a release gives its raylib for Linux (alankar/bridges/prebuilt-linux): what it is built from, but not
    whether this computer could add Wayland (a release's has it, when the computer making it can)."""
    from ...tools.install import games_pinned
    from ..linux import _zig_version
    return "libraylib-" + _fingerprint(games_pinned()["raylib"]["sha256"], _zig_version(), *RAYLIB_LINUX_FLAGS,
                                       LINUX_GLUE.read_text(encoding="utf-8")) + ".a"


def raylib_linux_library(say=None) -> Path:
    """raylib for Linux (libraylib.a), for glibc: a release's prebuilt one, or else built by Zig the first time a
    program needs it (or by 'alankar install games')."""
    import shutil
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from ..linux import PREBUILT, RECORD, bridge_target, for_glibc, system_flags, zig
    shipped = PREBUILT / raylib_prebuilt_name()
    if shipped.exists():
        return shipped
    with for_glibc():
        source = raylib_source()
        folder = raylib_linux_folder()
        made, marker = folder / "lib" / "libraylib.a", folder / ".alankar-installed"
        if made.exists() and marker.exists() and marker.read_text().strip() in (_linux_stamp(True),
                                                                                 _linux_stamp(False)):
            if os.environ.get(RECORD):
                Path(os.environ[RECORD]).mkdir(parents=True, exist_ok=True)
                shutil.copy2(made, Path(os.environ[RECORD]) / raylib_prebuilt_name())
            return made
        from ..linux import in_a_release
        if in_a_release() and not os.environ.get(RECORD):
            raise BuildError("raylib for Linux should have come prebuilt with this release, and it isn't there "
                             f"({raylib_prebuilt_name()}). Please report this; reinstalling Alankar may put it back.")
        system_flags(RAYLIB_X11, "game windows (X11)")  # (a plain message, with the apt package, if one is missing)
        wayland = _with_wayland()
        stamp = _linux_stamp(wayland)
        if say:
            say(f"  Building raylib for Linux with Zig (X11{' and Wayland' if wayland else ''}, OpenGL 3.3)...")
        folder.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=folder.name + ".building-", dir=folder.parent))
        work.chmod(0o755)  # (mkdtemp makes it for its owner alone)
        try:
            flags = ["-target", bridge_target(), *RAYLIB_LINUX_FLAGS, f"-I{source}",
                     f"-I{source / 'external' / 'glfw' / 'include'}"]
            if wayland:  # (GLFW's Wayland backend needs its protocols' code, made by wayland-scanner)
                protocols = work / "wayland"
                protocols.mkdir()
                for xml in sorted((source / "external" / "glfw" / "deps" / "wayland").glob("*.xml")):
                    for kind, suffix in (("client-header", "-client-protocol.h"),
                                         ("private-code", "-client-protocol-code.h")):
                        done = subprocess.run(["wayland-scanner", kind, str(xml), str(protocols / (xml.stem + suffix))],
                                              capture_output=True, text=True)
                        if done.returncode != 0:
                            raise BuildError(f"wayland-scanner couldn't make {xml.name}'s code for raylib:\n"
                                             f"{done.stdout}{done.stderr}".strip())
                flags += ["-D_GLFW_WAYLAND", "-DALANKAR_GLFW_WAYLAND", f"-I{protocols}"]
            flags += ["-idirafter", "/usr/include"]  # (X11's and Wayland's headers, after Zig's own glibc's)
            pieces = [(source / name, (["-DglfwInit=alankar_glfw_init"] if name == "rcore.c" else []))
                      for name in RAYLIB_SOURCES] + [(LINUX_GLUE, [])]

            def compile_one(piece) -> Path:
                path, extra = piece
                result = work / (path.stem + ".o")
                done = subprocess.run([*zig(), "cc", *flags, *extra, "-c", str(path), "-o", str(result)],
                                      capture_output=True, text=True)
                if done.returncode != 0:
                    raise BuildError(f"Zig's compiler couldn't build raylib's {path.name} for Linux:\n"
                                     f"{done.stdout}{done.stderr}".strip())
                return result

            with ThreadPoolExecutor(max_workers=min(len(pieces), os.cpu_count() or 1)) as pool:
                objects = list(pool.map(compile_one, pieces))
            (work / "lib").mkdir()
            done = subprocess.run([*zig(), "ar", "rcs", str(work / "lib" / made.name), *map(str, objects)],
                                  capture_output=True, text=True)
            if done.returncode != 0:
                raise BuildError(f"Zig couldn't put raylib together for Linux:\n{done.stdout}{done.stderr}".strip())
            for piece in objects:
                piece.unlink()
            if wayland:
                shutil.rmtree(work / "wayland")
            shutil.copy2(source.parent / "LICENSE", work / "LICENSE")
            (work / marker.name).write_text(stamp)
            if folder.exists():
                shutil.rmtree(folder)
            os.replace(work, folder)
        finally:
            if work.exists():
                shutil.rmtree(work, ignore_errors=True)
        if os.environ.get(RECORD):   # (the release builder keeps it: alankar/tools/release.py)
            Path(os.environ[RECORD]).mkdir(parents=True, exist_ok=True)
            shutil.copy2(made, Path(os.environ[RECORD]) / raylib_prebuilt_name())
        return made


def linux_raylib_header_parts() -> list[Path]:
    """raylib's headers a bridge that draws is built against (so a new raylib builds it again)."""
    source = raylib_source()
    return [source / "raylib.h", source / "rlgl.h", source / "raymath.h"]


def linux_inputs() -> list:
    """games_bridge.c, built for Linux (glibc) by Zig against raylib's headers."""
    from ..linux import compile_bridge
    return [compile_bridge(BRIDGE, flags=[f"-I{raylib_source()}"], parts=linux_raylib_header_parts())]


def draws_on_linux(sentences) -> bool:
    """Does the program draw with raylib: a game, the robot simulator shown in 3D, or heart signals and scans shown
    in a window or saved as pictures?"""
    from .pillar import uses_games
    from ..healthcare.pillar import draws as health_draws
    from ..robotics.pillar import shows_simulation
    return uses_games(sentences) or shows_simulation(sentences) or health_draws(sentences)


def linux_libraries() -> list[str]:
    """What a program that draws is linked with on Linux, beside libX11 (LINUX_SYSTEM): raylib, built in."""
    return [str(raylib_linux_library()), "-lm"]

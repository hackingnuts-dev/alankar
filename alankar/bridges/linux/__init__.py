"""Programs for Linux (x86-64): what one built with 'alankar build for linux' (or any build on Linux) stands on.

    windows_api.c   the few Windows functions Alankar's runtime calls, written for Linux (see the file)

A program for Linux is the same LLVM IR as for Windows, made for x86_64-linux-musl. Zig's C compiler (the pip
package ziglang, which 'build for web' and 'build for bare metal' already use) compiles windows_api.c once, into
Alankar's cache, and links the program with it and musl, statically: the program is one file that runs on any
x86-64 Linux (kernel 3.2 or newer), with nothing installed. That works the same from Windows (cross-compiling)
and from Linux.

A program that uses one of Linux's own libraries (GTK 4 for windows, PulseAudio for sound, CUPS for printing,
D-Bus, AT-SPI, ...: see SYSTEM) can't be one static file: those libraries come with the system and use glibc,
which a static musl program can't load. Such a program is made for x86_64-linux-gnu instead, at the version of
glibc this computer has, and linked dynamically, with everything it uses built for glibc too (each bridge is kept
in the cache once for each). It can only be built on Linux, where those libraries are; it runs on Linux computers
that have them (each pillar's docs say which packages).
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
SOURCES = ["windows_api.c"]
TRIPLE = "x86_64-unknown-linux-musl"
ZIG_TARGET = "x86_64-linux-musl"
FLAGS = ["-target", ZIG_TARGET, "-std=c11", "-O2", "-Wall", "-Wextra", "-fno-sanitize=all"]
LINK_FLAGS = ["-target", ZIG_TARGET, "-static", "-s"]  # (-s: no symbols for a debugger, as on Windows)
GLIBC_TRIPLE = "x86_64-unknown-linux-gnu"

# Linux's own libraries a pillar can use, by pkg-config's name for each, with the Ubuntu (Debian) package that
# brings what building with it needs: a program that uses one is linked with glibc, dynamically (see above).
SYSTEM = {
    "gtk4": "libgtk-4-dev", "libpulse-simple": "libpulse-dev", "libpulse": "libpulse-dev", "alsa": "libasound2-dev",
    "speech-dispatcher": "libspeechd-dev",
    "cups": "libcups2-dev", "dbus-1": "libdbus-1-dev", "atspi-2": "libatspi2.0-dev", "cairo": "libcairo2-dev",
    "fontconfig": "libfontconfig-dev", "freetype2": "libfreetype-dev", "icu-uc": "libicu-dev",
    "icu-i18n": "libicu-dev", "libpq": "libpq-dev", "python3-embed": "libpython3-dev", "x11": "libx11-dev",
    "gl": "libgl-dev", "glib-2.0": "libglib2.0-dev", "gio-2.0": "libglib2.0-dev",
    "gobject-2.0": "libglib2.0-dev",
    "harfbuzz": "libharfbuzz-dev", "gdk-pixbuf-2.0": "libgdk-pixbuf-2.0-dev",
    "xrandr": "libxrandr-dev", "xinerama": "libxinerama-dev", "xcursor": "libxcursor-dev", "xi": "libxi-dev",
    "wayland-client": "libwayland-dev", "wayland-cursor": "libwayland-dev", "wayland-egl": "libwayland-dev",
    "xkbcommon": "libxkbcommon-dev"}

# where Linux keeps its own libraries (pkg-config leaves these out, as every compiler but Zig looks there anyway)
SYSTEM_LIBRARY_FOLDERS = ("/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib")

_glibc_wanted: contextvars.ContextVar[bool] = contextvars.ContextVar("alankar_linux_glibc", default=False)


@functools.cache
def glibc_version() -> str:
    """This computer's glibc (on Linux): a program linked with it needs this version or newer."""
    found = os.confstr("CS_GNU_LIBC_VERSION") if hasattr(os, "confstr") else None  # "glibc 2.43"
    if not found or not found.startswith("glibc "):
        raise BuildError("This program uses Linux's own libraries, which need glibc, and this computer doesn't "
                         "seem to have it.")
    return found.split()[1]


def on_glibc() -> bool:
    """Is what is being built now for glibc (a program that uses Linux's own libraries), not musl?"""
    return _glibc_wanted.get()


def zig_target() -> str:
    return f"x86_64-linux-gnu.{glibc_version()}" if on_glibc() else ZIG_TARGET


def triple() -> str:
    return GLIBC_TRIPLE if on_glibc() else TRIPLE


@contextlib.contextmanager
def for_glibc(wanted: bool = True):
    """Build what is built inside this for glibc (when wanted), not musl."""
    token = _glibc_wanted.set(wanted)
    try:
        yield
    finally:
        _glibc_wanted.reset(token)


def built_on_linux_only(needs: dict[str, list[str]]) -> BuildError:
    """What building a program for Linux says on another computer, when the program uses glibc (for Linux's own
    libraries, or a library built for glibc): it can only be built on Linux, where they are."""
    uses = list(needs)
    what = uses[0] if len(uses) == 1 else ", ".join(uses[:-1]) + " and " + uses[-1]
    modules = list(dict.fromkeys(m for found in needs.values() for m in found))
    why = (f"which come with Linux itself ({', '.join(modules)}) and need its C library (glibc)" if modules else
           "which need Linux's own C library (glibc)")
    return BuildError(f"This program uses {what}, {why}, so it can only be built on Linux (or in WSL): run "
                      f"'alankar build' there.")


def system_flags(modules, what: str = "") -> tuple[list[str], list[str]]:
    """The compiler's and the linker's settings for some of Linux's own libraries (SYSTEM), from pkg-config:
    only on Linux, where they are. A library that isn't there is a plain message, with the command that installs
    it (which needs sudo, so the person runs it)."""
    import shutil
    import sys
    modules = list(dict.fromkeys(modules))
    if not sys.platform.startswith("linux") and not modules:  # (only glibc: a library that comes with Alankar's
        #                                                        downloads, such as ONNX Runtime, built for it)
        raise BuildError(f"This program uses {what or 'a library built for Linux'}, which needs Linux's own C library "
                         f"(glibc), so it can only be built on Linux (or in WSL): run 'alankar build' there.")
    if not modules:
        return [], []
    if not sys.platform.startswith("linux"):
        raise BuildError(f"This program uses {what or 'Linux libraries'}, which come with Linux itself "
                         f"({', '.join(modules)}), so it can only be built on Linux (or in WSL): run 'alankar build' "
                         f"there.")
    if shutil.which("pkg-config") is None:
        raise BuildError("Building this program needs pkg-config, to find Linux's own libraries: "
                         "sudo apt install pkg-config")
    missing = [m for m in modules if subprocess.run(["pkg-config", "--exists", m]).returncode != 0]
    if missing:
        packages = " ".join(dict.fromkeys(SYSTEM.get(m, m) for m in missing))
        raise BuildError(f"This program uses {what or 'Linux libraries'}, and building it needs "
                         f"{', '.join(missing)}, which this computer doesn't have yet. Install "
                         f"{'it' if len(missing) == 1 else 'them'} with: sudo apt install {packages}")
    return _pkg_config(tuple(modules))


@functools.cache
def _pkg_config(modules: tuple) -> tuple[list[str], list[str]]:
    cflags = subprocess.run(["pkg-config", "--cflags", *modules], capture_output=True, text=True, check=True)
    libs = subprocess.run(["pkg-config", "--libs", *modules], capture_output=True, text=True, check=True)
    # (Zig brings the C library's own headers, for the glibc version targeted: Linux's, in these two folders, are
    # left out, or the two sets mix. Some .pc files name them, on Ubuntu 24.04 for one.)
    system_headers = {"-I/usr/include", "-I/usr/include/x86_64-linux-gnu", "-I/usr/local/include"}
    return [f for f in cflags.stdout.split() if f.rstrip("/") not in system_headers], libs.stdout.split()


def zig() -> list[str]:
    from ...backend.web import zig as zig_command
    return zig_command()


def _flags() -> list[str]:
    from ... import __version__
    return ["-target", zig_target(), *FLAGS[2:], f'-DALANKAR_VERSION="{__version__}"']  # (outline_names.h)


def _fingerprint() -> str:
    made = hashlib.sha256()
    for name in (*SOURCES, "outline_names.h"):
        made.update(name.encode() + b"\0" + (HERE / name).read_bytes() + b"\1")
    made.update("\0".join(_flags()).encode())
    try:
        import ziglang
        made.update(str(Path(ziglang.__file__).parent).encode())
    except ImportError:
        pass
    return made.hexdigest()[:16]


def runtime_objects() -> list[Path]:
    """windows_api.c, compiled (once, then kept in Alankar's cache)."""
    from ..build import cache_folder
    folder = cache_folder() / f"linux-{_fingerprint()}"
    made = [folder / (Path(name).stem + ".o") for name in SOURCES]
    if all(piece.exists() for piece in made):
        return made
    work = Path(tempfile.mkdtemp(prefix=f"{folder.name}.building-", dir=folder.parent))  # (builds at once: each its own)
    for name, piece in zip(SOURCES, made):
        done = subprocess.run([*zig(), "cc", *_flags(), "-c", str(HERE / name), "-o", str(work / piece.name)],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise BuildError(f"Zig's C compiler couldn't build Alankar's {name} for Linux:\n"
                             f"{done.stdout}{done.stderr}".strip())
    folder.mkdir(exist_ok=True)
    for piece in made:
        os.replace(work / piece.name, piece)
    for piece in work.iterdir():
        piece.unlink()
    work.rmdir()
    return made


MSVC_NAMES = HERE / "msvc_names.h"  # (Microsoft's names for standard functions, which the bridges were written with)
# (-g0: no debugging information, which Zig's compiler adds unless told not to. A program is linked with -s, which
# drops it anyway, and a release's prebuilt bridges must not carry the folders they were built in)
_COMMON = ["-target", ZIG_TARGET, "-O2", "-g0", "-fno-sanitize=all", "-D_GNU_SOURCE", "-include", str(MSVC_NAMES)]
BRIDGE_C_FLAGS = [*_COMMON, "-std=gnu11"]
BRIDGE_CPP_FLAGS = [*_COMMON, "-std=c++17"]


# A bridge for glibc is compiled for this version of it, the oldest Alankar supports (llvmlite's), whatever this
# computer has: so one object, made when a release is, serves every computer, and never asks for a function a
# newer glibc's headers would give it another name (strtol is __isoc23_strtol from 2.38).
BRIDGE_GLIBC = "2.28"

# A release's bridges, made when it is (alankar/tools/release.py), by the portable name below: a person's
# computer then needs nothing to build a program that uses Linux's own libraries (no -dev packages, no pkg-config).
PREBUILT = HERE.parent / "prebuilt-linux"
RECORD = "ALANKAR_RECORD_PREBUILT"   # (set by the release builder: every bridge built is also copied there)


def in_a_release() -> bool:
    """Is this Alankar a release (its own Python, its bridges prebuilt), not its source?"""
    from ...own_folder import OWN_FOLDER
    return not (OWN_FOLDER / "pyproject.toml").is_file()


def builds_with(modules) -> bool:
    """Can programs that use these of Linux's own libraries (pkg-config's names) be built here? In a release, always
    (their bridges come prebuilt); from Alankar's source, when their headers are installed."""
    import shutil
    if in_a_release():
        return True
    return shutil.which("pkg-config") is not None and all(
        subprocess.run(["pkg-config", "--exists", m], capture_output=True).returncode == 0 for m in modules)


def bridge_target() -> str:
    return f"x86_64-linux-gnu.{BRIDGE_GLIBC}" if on_glibc() else ZIG_TARGET


def _bridge_flags(cplusplus: bool) -> list[str]:
    return ["-target", bridge_target(), *(BRIDGE_CPP_FLAGS if cplusplus else BRIDGE_C_FLAGS)[2:]]


def _portable(flag: str) -> str:
    """A setting without this computer's folders in it (Alankar's package, its home folder), so the same bridge
    has the same name on every computer."""
    from ..build import alankar_home
    package = str(HERE.parent.parent)
    flag = flag.replace(str(MSVC_NAMES), "<msvc_names.h>").replace(package, "<alankar>")
    return flag.replace(str(alankar_home()), "<home>")


def _zig_version() -> str:
    try:
        from importlib.metadata import version
        return version("ziglang")
    except Exception:  # noqa: BLE001 (Zig from elsewhere: its folder stands for its version)
        return _fingerprint()


CUPS_HEADER = Path("/usr/include/cups/cups.h")


def _compile_flags(modules, what: str) -> list[str]:
    """The compiler's settings for Linux's own libraries' headers (pkg-config's), asked for only when a bridge is
    compiled here (from Alankar's source; a release has its bridges prebuilt). CUPS: Ubuntu's cups.pc asks for
    GnuTLS's and Avahi's .pc files, which libcups2-dev doesn't bring, so its header, in /usr/include, does."""
    modules = list(modules)
    if "cups" in modules and subprocess.run(["pkg-config", "--exists", "cups"], capture_output=True).returncode != 0:
        if not CUPS_HEADER.exists():
            raise BuildError("Building this bridge needs CUPS' header, which this computer doesn't have yet. Install it "
                             "with: sudo apt install libcups2-dev")
        modules.remove("cups")
    return system_flags(modules, what)[0] if modules else []


def compile_bridge(source: Path, flags: list | tuple = (), parts: list | tuple = (), extra: str = "",
                   modules: list | tuple = (), what: str = "") -> Path:
    """A pillar's bridge (C, or C++ for a .cpp), compiled for Linux by Zig once, then kept in Alankar's cache,
    named by a fingerprint of everything that went into it: the source, the files it includes (parts), the
    settings, Linux's own libraries it is built against (modules, pkg-config's names: their headers' settings are
    asked for only when it is compiled here) and Zig itself. A C++ one is named NAME.cpp.o, so the program is
    linked with Zig's libc++. A release's prebuilt copy (PREBUILT) is used when there is one."""
    import shutil
    from ..build import cache_folder
    source = Path(source).resolve()
    cplusplus = source.suffix == ".cpp"
    base = [*_bridge_flags(cplusplus), *map(str, flags)]
    made = hashlib.sha256()
    for piece in (source, MSVC_NAMES, *map(Path, parts)):
        made.update(piece.name.encode() + b"\0" + piece.read_bytes() + b"\1")
    made.update(("\0".join(map(_portable, base)) + "\1" + "\0".join(modules) + "\1" + extra + "\1"
                 + _zig_version()).encode())
    name = f"{source.stem}-{made.hexdigest()[:16]}{'.cpp' if cplusplus else ''}.o"
    shipped = PREBUILT / name
    if shipped.exists():
        return shipped
    folder = cache_folder() / "linux-bridges"
    folder.mkdir(parents=True, exist_ok=True)
    result = folder / name
    if not result.exists():
        if modules and in_a_release() and not os.environ.get(RECORD):
            raise BuildError(f"Alankar's {source.name} for Linux should have come prebuilt with this release, and it "
                             f"isn't there ({name}). Please report this; reinstalling Alankar may put it back.")
        cflags = _compile_flags(modules, what)
        work = Path(tempfile.mkdtemp(prefix=f"{source.stem}.building-", dir=folder))  # (builds at once: each its own)
        try:
            done = subprocess.run([*zig(), "c++" if cplusplus else "cc", *base, *cflags, "-c", str(source), "-o",
                                   str(work / result.name)], capture_output=True, text=True)
            if done.returncode != 0:
                raise BuildError(f"Zig's compiler couldn't build Alankar's {source.name} for Linux:\n"
                                 f"{done.stdout}{done.stderr}".strip())
            os.replace(work / result.name, result)
        finally:
            for piece in work.iterdir():
                piece.unlink()
            work.rmdir()
    if os.environ.get(RECORD):
        Path(os.environ[RECORD]).mkdir(parents=True, exist_ok=True)
        shutil.copy2(result, Path(os.environ[RECORD]) / name)
    return result


GTK = HERE / "gtk_ui.c"


def gtk_inputs() -> list[Path]:
    """Windows, buttons, text boxes, labels, lists and menus, on GTK 4 (gtk_ui.c), built for glibc."""
    return [compile_bridge(GTK, modules=["gtk4"], what="windows (GTK 4)", parts=[HERE / "outline_names.h"])]


def link(program_object: Path, exe: Path, extra: list | tuple = (), libraries: list | tuple = ()) -> None:
    """Join the program with windows_api.c, its pillars' bridges and musl into one Linux program (with Zig's
    libc++ too, when a bridge is C++). For glibc (on_glibc): linked dynamically, with these of Linux's own
    libraries (system_flags' linker settings), and able to find libraries placed beside it ($ORIGIN)."""
    cplusplus = any(str(piece).endswith(".cpp.o") for piece in extra)
    flags = (["-target", zig_target(), "-s", "-Wl,-rpath,$ORIGIN", "-Wl,--enable-new-dtags",
              *(f"-L{folder}" for folder in SYSTEM_LIBRARY_FOLDERS if Path(folder).is_dir())] if on_glibc()
             else LINK_FLAGS)
    done = subprocess.run([*zig(), "c++" if cplusplus else "cc", *flags, "-o", str(exe), str(program_object),
                           *map(str, runtime_objects()), *map(str, extra), *map(str, libraries)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        missing = sorted(set(re.findall(r"undefined symbol: (\S+)", done.stdout + done.stderr)))
        if missing:
            raise BuildError("This program needs something Alankar doesn't have on Linux yet: " + ", ".join(missing)
                             + ". Please report this: the compiler should have said which sentence needs it.")
        raise BuildError(f"Linking for Linux failed:\n{done.stdout}{done.stderr}".strip())
    try:
        exe.chmod(0o755)  # (on Linux: so it can be run; on Windows, nothing)
    except OSError:
        pass

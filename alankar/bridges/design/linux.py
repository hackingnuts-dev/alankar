"""The design and 3D pillar on Linux: OpenCASCADE built from the same pinned source as on Windows, by Zig, into
shared libraries, and the bridge (design_bridge.cpp) built against them into libalankar_design.so.

    ~/.alankar/cache/occt-8.0.2-linux-gnu/   inc/ (OCCT's headers), lib/ (its .so files, each under the name a
                                             program looks for, its SONAME), the LGPL 2.1 and Open CASCADE's
                                             exception (ALANKAR_OCCT_LINUX chooses another folder)

OCCT is built once (the folder's marker says from what, and how: a new version or new settings build it again),
with CMake and Ninja from Alankar's Python (requirements-linux-build.lock) and Zig's C and C++ compilers for
x86-64 Linux with glibc, with Zig's own C++ library, libc++. Each .so carries its own copy of libc++, hidden inside
it (Zig links it so), so a program needs nothing from the system's C++ (libstdc++) and nothing of OCCT's is seen by
another library's C++. The bridge is built the same way: what the program calls is plain C.

A program that makes shapes is linked with glibc, dynamically, and 'alankar build' puts libalankar_design.so and
exactly the OCCT libraries it needs beside it (the program finds them there: $ORIGIN), with the licence: as on
Windows, they are separate files, which can be replaced, as the LGPL asks.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "design_bridge.cpp"
BRIDGE_NAME = "libalankar_design.so"
LICENCES = ("LICENSE_LGPL_21.txt", "OCCT_LGPL_EXCEPTION.txt")
FLAGS = ["-O2", "-std=c++17", "-fPIC", "-fno-sanitize=all", "-fvisibility=hidden", "-D_GNU_SOURCE",
         "-Wno-deprecated-declarations"]


def _pinned() -> dict:
    from ...tools.install import design_pinned
    return design_pinned()["occt"]


def occt_linux_folder() -> Path:
    """Where OCCT built for Linux is kept (ALANKAR_OCCT_LINUX chooses another)."""
    if os.environ.get("ALANKAR_OCCT_LINUX"):
        return Path(os.environ["ALANKAR_OCCT_LINUX"])
    from ..build import alankar_home
    return alankar_home() / "cache" / f"occt-{_pinned()['version']}-linux-gnu"


def _zig_folder() -> Path:
    try:
        import ziglang
    except ImportError:
        raise BuildError("Building OpenCASCADE for Linux needs Zig: python -m pip install \"ziglang==0.17.1\"") \
            from None
    return Path(ziglang.__file__).parent


def _target() -> str:
    from ..linux import glibc_version
    return f"x86_64-linux-gnu.{glibc_version()}"


def occt_linux_stamp() -> str:
    """What the built OCCT came from: the source, the settings, the toolkits and the compiler (a change to any
    builds it again)."""
    occt = _pinned()
    settings = "\0".join([*occt["build"], *occt["cmake"], *occt.get("cmake_linux", []), _target(),
                          str(_zig_folder())])
    return f"{occt['sha256']} {hashlib.sha256(settings.encode()).hexdigest()[:16]}"


def _marker(folder: Path) -> Path:
    return folder / ".alankar-installed"


def occt_linux_installed() -> bool:
    if os.environ.get("ALANKAR_OCCT_LINUX"):
        return (occt_linux_folder() / "inc" / "Standard_Version.hxx").exists()
    if not sys.platform.startswith("linux"):
        return False
    marker = _marker(occt_linux_folder())
    try:
        return marker.exists() and marker.read_text().strip() == occt_linux_stamp()
    except BuildError:
        return False


def cmake_and_ninja() -> tuple[Path, Path]:
    """CMake and Ninja, from Alankar's own Python on Linux (requirements-linux-build.lock)."""
    found = []
    for name in ("cmake", "ninja"):
        beside = Path(sys.executable).parent / name
        tool = beside if beside.exists() else shutil.which(name)
        if tool is None:
            from ...tools.install import InstallError
            raise InstallError("Building OpenCASCADE on Linux needs CMake and Ninja, which come as Python packages: "
                               "uv pip install --python ~/.venvs/alankar --require-hashes -r "
                               "requirements-linux-build.lock (in Alankar's folder).")
        found.append(Path(tool))
    return found[0], found[1]


def _wrappers(folder: Path) -> dict[str, Path]:
    """Small scripts CMake runs as its compilers: Zig's, for x86-64 Linux with this computer's glibc."""
    zig = _zig_folder() / "zig"
    made = {}
    for name, words in (("cc", "cc"), ("c++", "c++"), ("ar", "ar"), ("ranlib", "ranlib")):
        script = folder / f"zig-{name}"
        target = f" -target {_target()} -fno-sanitize=all" if name in ("cc", "c++") else ""
        script.write_text(f'#!/bin/sh\nexec "{zig}" {words}{target} "$@"\n', encoding="utf-8")
        script.chmod(0o755)
        made[name] = script
    return made


def _soname(path: Path) -> str:
    from ..linux.shared import soname
    return soname(path) or path.name


def build_occt_for_linux(download, say) -> None:
    """Unpack the source, build the toolkits with CMake, Ninja and Zig, keep inc/, lib/ and the licence, and delete
    the rest."""
    import tarfile
    from ...tools.install import InstallError
    occt = _pinned()
    final = occt_linux_folder()
    home = final.with_name(final.name + ".building")
    source, build = home / "s", home / "b"
    if home.exists():
        shutil.rmtree(home)
    source.mkdir(parents=True)
    cmake, ninja = cmake_and_ninja()
    say("  Unpacking OpenCASCADE's source...")
    top = occt["folder"] + "/"
    with tarfile.open(download.cached, "r:gz") as tar:
        for entry in tar:
            inside = entry.name[len(top):] if entry.name.startswith(top) else ""
            if not entry.isfile() or not inside or inside.split("/")[0] in ("dox", "tests", "data", "samples"):
                continue
            target = source / inside
            if not target.resolve().is_relative_to(source.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The OpenCASCADE tarball has an unsafe name in it: {entry.name}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(entry) as data, open(target, "wb") as out:
                shutil.copyfileobj(data, out)
    tools = _wrappers(home)
    log = final.with_name(final.name + ".build.log")
    env = {**os.environ, "PATH": f"{ninja.parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    with open(log, "w", encoding="utf-8") as out:
        say("  Setting up the build (CMake)...")
        done = subprocess.run([str(cmake), "-G", "Ninja", "-S", str(source), "-B", str(build),
                               f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_C_COMPILER={tools['cc']}",
                               f"-DCMAKE_CXX_COMPILER={tools['c++']}", f"-DCMAKE_AR={tools['ar']}",
                               f"-DCMAKE_RANLIB={tools['ranlib']}", *occt["cmake"], *occt.get("cmake_linux", [])],
                              stdout=out, stderr=subprocess.STDOUT, env=env, cwd=home, stdin=subprocess.DEVNULL)
        if done.returncode != 0:
            raise InstallError(f"CMake couldn't set up OpenCASCADE's build; what it said is in {log}.")
        say(f"  Building OpenCASCADE with Zig, on {os.cpu_count()} processors (some minutes with many processors, "
            f"longer with few)...")
        started = time.monotonic()
        running = subprocess.Popen([str(ninja), "-C", str(build), *occt["build"]], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, env=env, cwd=home, text=True, errors="replace",
                                   stdin=subprocess.DEVNULL)
        said = 0
        for line in running.stdout:
            out.write(line)
            if line.startswith("[") and "/" in line[:16] and "]" in line:
                try:
                    done_count, total = (int(n) for n in line[1:line.index("]")].split("/"))
                except ValueError:
                    continue
                if done_count * 10 // total > said:
                    said = done_count * 10 // total
                    say(f"    {said * 10}% ({done_count} of {total} files, {time.monotonic() - started:.0f} s)")
        if running.wait() != 0:
            raise InstallError(f"OpenCASCADE didn't build; what the compiler said is in {log}.")
    say("  Keeping its headers, libraries and licence...")
    _assemble(source, build, final, log)
    shutil.rmtree(home, ignore_errors=True)


def _assemble(source: Path, build: Path, final: Path, log: Path) -> None:
    """inc/ (the headers), lib/ (each library under its SONAME, with the linker's name beside it) and the licence,
    from the build, into final."""
    from ...tools.install import InstallError, _real_header
    work = final.with_name(final.name + ".assembling")
    if work.exists():
        shutil.rmtree(work)
    for part in ("inc", "lib"):
        (work / part).mkdir(parents=True)
    headers = build / "inc" if (build / "inc").is_dir() else build / "include" / "opencascade"  # (Unix's layout)
    for header in headers.iterdir():
        shutil.copyfile(_real_header(header), work / "inc" / header.name)
    built = sorted(p for p in build.rglob("libTK*.so*") if p.is_file() and not p.is_symlink())
    if not built:
        raise InstallError(f"OpenCASCADE's build made no libraries; what it said is in {log}.")
    for library in built:
        name = _soname(library)  # (libTKernel.so.8.0: the name a program linked with it looks for)
        shutil.copy2(library, work / "lib" / name)
        plain = name.split(".so")[0] + ".so"  # (libTKernel.so: the name the linker looks for)
        if plain != name and not (work / "lib" / plain).exists():
            (work / "lib" / plain).symlink_to(name)
    for name in LICENCES:
        shutil.copy2(source / name, work / name)
    if final.exists():
        shutil.rmtree(final)
    os.replace(work, final)
    _marker(final).write_text(occt_linux_stamp())


def install_design_for_linux(yes: bool = False, say=print, ask=input) -> int:
    """'alankar install design' on Linux: OCCT's pinned source (the copy already in the cache, when its size and
    SHA-256 match, otherwise downloaded and checked), built once by Zig."""
    from ...tools.install import _get, occt_download, size_text
    download = occt_download()
    version = _pinned()["version"]
    if occt_linux_installed():
        say(f"OpenCASCADE {version} for Linux is already built.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The design and 3D pillar is built on OpenCASCADE {version} (LGPL, shared libraries): its source, "
            f"{download.name} ({'already downloaded' if not needed else size_text(download.size)}), is built once "
            f"on this computer, by Zig.")
        say(f"Building it takes some minutes and about 2 GB of space while it runs; afterwards about 100 MB is "
            f"kept, in {occt_linux_folder()}.")
        if not yes:
            try:
                answer = ask(("Download and build it?" if needed else "Build it?") + " (yes or no) ").strip().lower()
            except EOFError:
                answer = ""
            if answer not in ("y", "yes"):
                say("Nothing was downloaded or built.")
                return 1
        cmake_and_ninja()  # (before downloading: without them nothing can be built)
        _get(download, say)
        build_occt_for_linux(download, say)
    bridge_library()
    say("The design and 3D pillar is ready for Linux.")
    return 0


# --- the bridge ---------------------------------------------------------------------------------------------------

def occt() -> Path:
    if not occt_linux_installed():
        from . import OcctMissing
        raise OcctMissing("This program makes shapes, and the design and 3D pillar is built on OpenCASCADE, which "
                          "isn't built for Linux on this computer yet. Run 'alankar install design' (it says how big "
                          "the download is and asks first).")
    return occt_linux_folder()


def bridge_library() -> Path:
    """libalankar_design.so, built (once) from design_bridge.cpp against OCCT for Linux, and kept in the cache in a
    folder named by a fingerprint of what went into it."""
    from ..build import cache_folder
    from ..linux import zig
    folder = occt()
    stamp = _marker(folder).read_text() if _marker(folder).exists() else str(folder)
    flags = ["-target", _target(), *FLAGS, f"-I{folder / 'inc'}"]
    libraries = [f"-L{folder / 'lib'}", *(f"-l{name}" for name in _pinned()["link"])]
    made = hashlib.sha256()
    made.update(BRIDGE.read_bytes() + b"\0" + "\0".join(flags + libraries).encode() + b"\0" + stamp.encode() +
                str(_zig_folder()).encode())
    result = cache_folder() / "linux-bridges" / f"design-{made.hexdigest()[:16]}" / BRIDGE_NAME
    if result.exists():
        return result
    result.parent.mkdir(parents=True, exist_ok=True)
    partly = result.with_name(BRIDGE_NAME + f".{os.getpid()}.part")
    done = subprocess.run([*zig(), "c++", *flags, "-shared", "-o", str(partly), str(BRIDGE), *libraries,
                           f"-Wl,-soname,{BRIDGE_NAME}", "-Wl,-rpath,$ORIGIN", "-Wl,--enable-new-dtags", "-s"],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode != 0:
        partly.unlink(missing_ok=True)
        raise BuildError(f"Zig's compiler couldn't build Alankar's design_bridge.cpp for Linux:\n"
                         f"{done.stdout}{done.stderr}".strip())
    os.replace(partly, result)
    return result


def view_inputs() -> list[Path]:
    """design_view.c, the window a shape is shown in, built for Linux (glibc) by Zig against raylib's headers."""
    from ..games import linux_raylib_header_parts, raylib_source
    from ..linux import compile_bridge
    return [compile_bridge(HERE / "design_view.c", flags=[f"-I{raylib_source()}"], parts=linux_raylib_header_parts())]


def link_libraries() -> list[str]:
    """The linker's settings for a program that makes shapes: the bridge (found beside the program when it runs)."""
    return [str(bridge_library()), f"-Wl,-rpath-link,{occt() / 'lib'}"]


def libraries() -> list[Path]:
    """libalankar_design.so and exactly the OCCT libraries it needs (and they need)."""
    from ..linux.shared import needed
    return needed(bridge_library(), [occt() / "lib"])


def place_libraries(exe: Path) -> list[Path]:
    """The libraries beside the program, with OCCT's licence (as hard links where the disk allows it, otherwise as
    copies; ones already there and unchanged are left alone)."""
    from ..linux.shared import place
    return place([*libraries(), *(occt() / name for name in LICENCES)], exe.parent)

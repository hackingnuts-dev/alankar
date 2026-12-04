"""alankar install ai: get what the AI pillar is built on, checked against the pinned values, then check the
graphics card really works. alankar install games: get raylib's source (pinned in toolchain/games.toml) and build
it once. alankar install media: get FFmpeg. alankar install design: get OpenCASCADE's source (pinned in
toolchain/design.toml) and build it once. alankar install security: get libsodium (pinned in toolchain/security.toml).

What is downloaded, its size and its fingerprint are pinned in alankar/toolchain/ai.toml, so every computer
installs exactly the same files. Before downloading, it says what and how big, and asks. A file is used only
if its size and SHA-256 (and, for MNIST, MD5) match the pinned values exactly; otherwise it is deleted and
nothing is unpacked.

    ~/.alankar/cache/                  the downloads, kept (unpacking again never downloads again)
    ~/.alankar/libtorch/2.12.1-cu132/  LibTorch, unpacked
    ~/.alankar/data/mnist/             the handwritten digits

ALANKAR_HOME moves all of it somewhere else.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.request
import zipfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..bridges.build import alankar_home
from ..errors import BuildError

PINNED = Path(__file__).parents[1] / "toolchain" / "ai.toml"
_AGENT = "alankar-installer"  # (no personal details in what is sent)


class InstallError(BuildError):
    """Something went wrong getting or checking the AI pillar's files."""


@cache
def pinned() -> dict:
    with open(PINNED, "rb") as f:
        return tomllib.load(f)


def libtorch_folder() -> Path:
    """Where LibTorch is unpacked: it has include/ and lib/ (ALANKAR_LIBTORCH chooses another)."""
    if os.environ.get("ALANKAR_LIBTORCH"):
        return Path(os.environ["ALANKAR_LIBTORCH"])
    torch = pinned()["libtorch"]
    return alankar_home() / "libtorch" / f"{torch['version']}-cu{torch['cuda'].replace('.', '')}"


def mnist_folder() -> Path:
    return alankar_home() / "data" / pinned()["mnist"]["folder"]


def cache_folder() -> Path:
    return alankar_home() / "cache"


def _marker(folder: Path) -> Path:
    return folder / ".alankar-installed"


def libtorch_installed() -> bool:
    if os.environ.get("ALANKAR_LIBTORCH"):
        return (libtorch_folder() / "include").is_dir()
    marker = _marker(libtorch_folder())
    return marker.exists() and marker.read_text().strip() == pinned()["libtorch"]["sha256"]


def mnist_installed() -> bool:
    return all((mnist_folder() / f["name"].removesuffix(".gz")).exists() for f in pinned()["mnist"]["files"])


@dataclass(frozen=True)
class Download:
    name: str
    url: str
    size: int
    sha256: str
    md5: str = ""
    what: str = ""

    @property
    def cached(self) -> Path:
        return cache_folder() / self.name


def downloads() -> list[Download]:
    torch = pinned()["libtorch"]
    mnist = pinned()["mnist"]
    return [Download(torch["file"], torch["url"], torch["size"], torch["sha256"], what=torch["what"]),
            *(Download("mnist-" + f["name"], f["url"], f["size"], f["sha256"], f["md5"], mnist["what"])
              for f in mnist["files"])]


def size_text(size: int) -> str:
    for unit, step in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if size >= step:
            return f"{size / step:.2f} {unit}"
    return f"{size} bytes"


# --- checking ---------------------------------------------------------------------------------------

def fingerprints(path: Path) -> tuple[str, str]:
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 22):
            sha.update(chunk)
            md5.update(chunk)
    return sha.hexdigest(), md5.hexdigest()


def check_file(download: Download, path: Path) -> None:
    """Refuse a file that isn't exactly the pinned one (it is deleted, so it is never used)."""
    size = path.stat().st_size
    problem = None
    if size != download.size:
        problem = f"it is {size:,} bytes, but should be {download.size:,}"
    else:
        sha, md5 = fingerprints(path)
        if sha != download.sha256:
            problem = f"its SHA-256 is {sha}, but should be {download.sha256}"
        elif download.md5 and md5 != download.md5:
            problem = f"its MD5 is {md5}, but torchvision publishes {download.md5}"
    if problem:
        path.unlink()
        raise InstallError(f"{download.name} isn't the file Alankar expects: {problem}. I deleted it and stopped, "
                           f"so nothing was unpacked. Try again; if it happens again, the file on the server has "
                           f"changed, and {PINNED.name} needs checking before it is trusted.")


# --- downloading ------------------------------------------------------------------------------------

def _fetch(download: Download, say) -> None:
    part = download.cached.with_name(download.cached.name + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(download.url, headers={"User-Agent": _AGENT})
    if have:
        request.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(request, timeout=60) as answer:
        if have and answer.status != 206:  # the server won't carry on where it stopped: start again
            have = 0
        with open(part, "ab" if have else "wb") as out:
            last = 0.0
            while chunk := answer.read(1 << 20):
                out.write(chunk)
                have += len(chunk)
                if time.monotonic() - last > 1 or have == download.size:
                    last = time.monotonic()
                    say(f"\r  {download.name}: {size_text(have)} of {size_text(download.size)} "
                        f"({100 * have // max(download.size, 1)}%)", end="")
    say("")
    os.replace(part, download.cached)


def _get(download: Download, say) -> None:
    """Make sure the cache holds exactly this file: downloaded if it isn't there (or isn't right)."""
    if download.cached.exists():
        try:
            check_file(download, download.cached)
            say(f"  {download.name}: already downloaded, and it matches.")
            return
        except InstallError:
            say(f"  {download.name}: the copy downloaded before doesn't match; downloading it again.")
    _fetch(download, say)
    check_file(download, download.cached)
    say(f"  {download.name}: size and SHA-256 match" + (" (and torchvision's MD5)." if download.md5 else "."))


# --- unpacking --------------------------------------------------------------------------------------

def _unpack_libtorch(download: Download, say) -> None:
    folder = libtorch_folder()
    if libtorch_installed():
        return
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    say(f"  Unpacking LibTorch into {folder} ({size_text(pinned()['libtorch']['unpacked_size'])})...")
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            inside = entry.filename.split("/", 1)[1] if "/" in entry.filename else ""
            if not inside or entry.is_dir():
                continue
            target = work / inside
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The LibTorch zip has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(pinned()["libtorch"]["sha256"])


def _unpack_mnist(say) -> None:
    folder = mnist_folder()
    folder.mkdir(parents=True, exist_ok=True)
    for download in downloads()[1:]:
        target = folder / download.name.removeprefix("mnist-").removesuffix(".gz")
        if not target.exists():
            with gzip.open(download.cached) as source, open(target.with_suffix(".part"), "wb") as out:
                shutil.copyfileobj(source, out)
            os.replace(target.with_suffix(".part"), target)
    say(f"  The handwritten digits are in {folder}.")


# --- the graphics card --------------------------------------------------------------------------------

@dataclass
class GpuCheck:
    cuda: bool
    device: str        # the card's name, or "" with no card
    seconds: float     # the matrix multiply, on the card (or the processor)
    right: bool        # its answer matched the processor's
    text: str          # all it said


def check_gpu() -> GpuCheck:
    """Build and run a small LibTorch program: is CUDA there, and does a matrix multiply on the card give the
    same answer as on the processor?"""
    from ..bridges.torch import build_tool, run_tool
    exe = build_tool(Path(__file__).parents[1] / "bridges" / "torch" / "gpu_check.cpp")
    said = run_tool(exe)
    found = dict(line.split("=", 1) for line in said.splitlines() if "=" in line)
    return GpuCheck(found.get("cuda") == "yes", found.get("device", ""), float(found.get("seconds", "nan")),
                    found.get("right") == "yes", said)


# --- the command --------------------------------------------------------------------------------------

def install_ai(yes: bool = False, say=print, ask=input) -> int:
    wanted = [d for d in downloads() if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
    if not (libtorch_installed() and mnist_installed()):
        total = sum(d.size for d in wanted)
        say("The AI pillar needs:")
        for d in downloads():
            state = "already downloaded" if d not in wanted else size_text(d.size)
            say(f"  {d.name} ({state})")
        say(f"LibTorch unpacks to {size_text(pinned()['libtorch']['unpacked_size'])} in {libtorch_folder()}.")
        if wanted:
            say(f"That is {size_text(total)} to download into {cache_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        for d in downloads():
            _get(d, say)
        _unpack_libtorch(downloads()[0], say)
        _unpack_mnist(say)
    else:
        say(f"LibTorch {pinned()['libtorch']['version']} and the handwritten digits are already installed.")
    say("Checking the graphics card with LibTorch...")
    check = check_gpu()
    if check.cuda and check.right:
        say(f"The AI pillar is ready. Networks will run on the graphics card: {check.device} "
            f"(a 4096 by 4096 matrix multiply took {check.seconds * 1000:.1f} ms, and its answer was right).")
        return 0
    if check.cuda:
        say(f"Problem: the graphics card ({check.device}) gave a wrong answer to a matrix multiply.\n{check.text}")
        return 3
    say("There is no NVIDIA graphics card LibTorch can use here, so networks will run on the processor (slower, but "
        "they work).")
    return 0


# --- the graphics and games pillar: raylib ---------------------------------------------------------------

GAMES_PINNED = Path(__file__).parents[1] / "toolchain" / "games.toml"


@cache
def games_pinned() -> dict:
    with open(GAMES_PINNED, "rb") as f:
        return tomllib.load(f)


def raylib_download() -> Download:
    raylib = games_pinned()["raylib"]
    return Download(raylib["file"], raylib["url"], raylib["size"], raylib["sha256"], what=raylib["what"])


def raylib_folder() -> Path:
    """Where raylib's source is unpacked: it has src/ and LICENSE (ALANKAR_RAYLIB chooses another)."""
    if os.environ.get("ALANKAR_RAYLIB"):
        return Path(os.environ["ALANKAR_RAYLIB"])
    return alankar_home() / "raylib" / games_pinned()["raylib"]["version"]


def raylib_installed() -> bool:
    if os.environ.get("ALANKAR_RAYLIB"):
        return (raylib_folder() / "src" / "raylib.h").exists()
    marker = _marker(raylib_folder())
    return marker.exists() and marker.read_text().strip() == games_pinned()["raylib"]["sha256"]


def _unpack_raylib(download: Download, say) -> None:
    """Only src/ and LICENSE: the examples, games and pictures in the tarball aren't needed to build it."""
    import tarfile
    folder = raylib_folder()
    top = games_pinned()["raylib"]["folder"] + "/"
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with tarfile.open(download.cached, "r:gz") as tar:
        for entry in tar:
            inside = entry.name[len(top):] if entry.name.startswith(top) else ""
            if not entry.isfile() or not (inside.startswith("src/") or inside == "LICENSE"):
                continue
            target = work / inside
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The raylib tarball has an unsafe name in it: {entry.name}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(games_pinned()["raylib"]["sha256"])


def install_games(yes: bool = False, say=print, ask=input) -> int:
    download = raylib_download()
    version = games_pinned()["raylib"]["version"]
    if not raylib_installed():
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The graphics and games pillar needs raylib {version}'s source: {download.name} "
            f"({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; only its src/ folder "
                f"(about 15 MB) is unpacked, into {raylib_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        say(f"  Unpacking raylib's source into {raylib_folder()}...")
        _unpack_raylib(download, say)
    else:
        say(f"raylib {version} is already installed.")
    say("Building raylib with Microsoft's compiler (once; later games reuse it)...")
    from ..bridges.games import raylib_library
    library = raylib_library()
    say(f"The graphics and games pillar is ready: {library.name} ({size_text(library.stat().st_size)}).")
    return 0


# --- the media pillar: FFmpeg --------------------------------------------------------------------------------

MEDIA_PINNED = Path(__file__).parents[1] / "toolchain" / "media.toml"


@cache
def media_pinned() -> dict:
    with open(MEDIA_PINNED, "rb") as f:
        return tomllib.load(f)


def ffmpeg_download() -> Download:
    ffmpeg = media_pinned()["ffmpeg"]
    return Download(ffmpeg["file"], ffmpeg["url"], ffmpeg["size"], ffmpeg["sha256"], what=ffmpeg["what"])


def ffmpeg_folder() -> Path:
    """Where FFmpeg is unpacked: it has include/, lib/ and bin/ (ALANKAR_FFMPEG chooses another)."""
    if os.environ.get("ALANKAR_FFMPEG"):
        return Path(os.environ["ALANKAR_FFMPEG"])
    return alankar_home() / "ffmpeg" / media_pinned()["ffmpeg"]["version"]


def ffmpeg_installed() -> bool:
    if os.environ.get("ALANKAR_FFMPEG"):
        return (ffmpeg_folder() / "include" / "libavformat" / "avformat.h").exists()
    marker = _marker(ffmpeg_folder())
    return marker.exists() and marker.read_text().strip() == media_pinned()["ffmpeg"]["sha256"]


def _unpack_ffmpeg(download: Download, say) -> None:
    """include/, lib/, bin/ and LICENSE.txt (not its documentation)."""
    folder = ffmpeg_folder()
    top = media_pinned()["ffmpeg"]["folder"] + "/"
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            inside = entry.filename[len(top):] if entry.filename.startswith(top) else ""
            if entry.is_dir() or not (inside.split("/")[0] in ("include", "lib", "bin") or inside == "LICENSE.txt"):
                continue
            target = work / inside
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The FFmpeg zip has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(media_pinned()["ffmpeg"]["sha256"])


def install_media(yes: bool = False, say=print, ask=input) -> int:
    download = ffmpeg_download()
    version = media_pinned()["ffmpeg"]["version"]
    if ffmpeg_installed():
        say(f"FFmpeg {version} is already installed.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The media pillar needs FFmpeg {version} (LGPL, shared libraries): {download.name} "
            f"({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; it is unpacked into "
                f"{ffmpeg_folder()} (about {size_text(media_pinned()['ffmpeg']['unpacked_size'])}).")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        say(f"  Unpacking FFmpeg into {ffmpeg_folder()}...")
        _unpack_ffmpeg(download, say)
    if not raylib_installed():
        say("Video is shown, and sound played, through the graphics and games pillar: run 'alankar install games' "
            "too.")
        return 0
    from ..bridges.media import bridge_object
    bridge_object()
    say("The media pillar is ready.")
    return 0


# --- the design and 3D pillar: OpenCASCADE --------------------------------------------------------------------

DESIGN_PINNED = Path(__file__).parents[1] / "toolchain" / "design.toml"


@cache
def design_pinned() -> dict:
    with open(DESIGN_PINNED, "rb") as f:
        return tomllib.load(f)


def occt_download() -> Download:
    occt = design_pinned()["occt"]
    return Download(occt["file"], occt["url"], occt["size"], occt["sha256"], what=occt["what"])


def occt_folder() -> Path:
    """Where OCCT is, once built: inc/ (its headers), lib/, bin/ (its DLLs) and its licence (ALANKAR_OCCT chooses
    another)."""
    if os.environ.get("ALANKAR_OCCT"):
        return Path(os.environ["ALANKAR_OCCT"])
    return alankar_home() / "occt" / design_pinned()["occt"]["version"]


def _occt_stamp() -> str:
    """What the built OCCT came from: the source, and how it was built (so a change to either builds it again)."""
    occt = design_pinned()["occt"]
    settings = hashlib.sha256("\0".join([*occt["build"], *occt["cmake"]]).encode()).hexdigest()[:16]
    return f"{occt['sha256']} {settings}"


def occt_installed() -> bool:
    if os.environ.get("ALANKAR_OCCT"):
        return (occt_folder() / "inc" / "Standard_Version.hxx").exists()
    marker = _marker(occt_folder())
    return marker.exists() and marker.read_text().strip() == _occt_stamp()


def build_tools() -> tuple[Path, Path]:
    """CMake and Ninja, as they come with Visual Studio's Build Tools (its C++ workload installs both)."""
    from ..backend.msvc_linker import _find_visual_studio
    root = _find_visual_studio() / "Common7" / "IDE" / "CommonExtensions" / "Microsoft" / "CMake"
    cmake, ninja = root / "CMake" / "bin" / "cmake.exe", root / "Ninja" / "ninja.exe"
    for tool in (cmake, ninja):
        if not tool.exists():
            raise InstallError(f"Building OpenCASCADE needs CMake and Ninja, which come with Visual Studio's C++ "
                               f"tools, but {tool} isn't there. Add 'C++ CMake tools for Windows' in the Visual "
                               f"Studio Installer.")
    return cmake, ninja


def _real_header(path: Path) -> Path:
    """OCCT's build puts a one-line header in inc/ for each that includes the real one in the source: that one."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.stat().st_size < 4096 and (start := text.find('#include "')) >= 0:
        return Path(text[start + 10:text.index('"', start + 10)])
    return path


def _build_occt(download: Download, say) -> None:
    """Unpack the source, build the toolkits with CMake and Ninja, keep inc/, lib/, bin/ and the licence, and delete
    the rest. The folders are short (~/.alankar/occt/s and b): some of OCCT's file names are long, and Windows
    refuses paths over 260 characters."""
    import tarfile
    from ..backend.msvc_linker import msvc_environment
    occt = design_pinned()["occt"]
    home, final = alankar_home() / "occt", occt_folder()
    source, build = home / "s", home / "b"
    for folder in (source, build):
        if folder.exists():
            shutil.rmtree(folder)
    source.mkdir(parents=True)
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
    cmake, ninja = build_tools()
    cl, env = msvc_environment()
    log = home / "build.log"
    with open(log, "w", encoding="utf-8") as out:
        say("  Setting up the build (CMake)...")
        done = subprocess.run([str(cmake), "-G", "Ninja", "-S", str(source), "-B", str(build),
                               f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_C_COMPILER={cl}",
                               f"-DCMAKE_CXX_COMPILER={cl}", *occt["cmake"]], stdout=out, stderr=subprocess.STDOUT,
                              env=env, cwd=home)
        if done.returncode != 0:
            raise InstallError(f"CMake couldn't set up OpenCASCADE's build; what it said is in {log}.")
        say(f"  Building OpenCASCADE with Microsoft's compiler, on {os.cpu_count()} processors (a few minutes "
            f"with many processors, longer with few)...")
        started = time.monotonic()
        running = subprocess.Popen([str(ninja), "-C", str(build), *occt["build"]], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, env=env, cwd=home, text=True, errors="replace")
        said = 0
        for line in running.stdout:
            out.write(line)
            if line.startswith("[") and "/" in line[:16]:
                done_count, total = (int(n) for n in line[1:line.index("]")].split("/"))
                if done_count * 10 // total > said:
                    said = done_count * 10 // total
                    say(f"    {said * 10}% ({done_count} of {total} files, {time.monotonic() - started:.0f} s)")
        if running.wait() != 0:
            raise InstallError(f"OpenCASCADE didn't build; what the compiler said is in {log}.")
    say("  Keeping its headers, libraries and DLLs...")
    work = final.with_name(final.name + ".assembling")
    if work.exists():
        shutil.rmtree(work)
    for part in ("inc", "lib", "bin"):
        (work / part).mkdir(parents=True)
    for header in (build / "inc").iterdir():
        shutil.copyfile(_real_header(header), work / "inc" / header.name)
    built = build / "win64" / "vc14"
    for dll in (built / "bin").glob("*.dll"):
        shutil.copy2(dll, work / "bin" / dll.name)
        if (built / "lib" / (dll.stem + ".lib")).exists():
            shutil.copy2(built / "lib" / (dll.stem + ".lib"), work / "lib" / (dll.stem + ".lib"))
    for name in ("LICENSE_LGPL_21.txt", "OCCT_LGPL_EXCEPTION.txt"):
        shutil.copy2(source / name, work / name)
    if final.exists():
        shutil.rmtree(final)
    os.replace(work, final)
    for folder in (source, build):
        shutil.rmtree(folder, ignore_errors=True)
    _marker(final).write_text(_occt_stamp())


def install_design(yes: bool = False, say=print, ask=input) -> int:
    download = occt_download()
    version = design_pinned()["occt"]["version"]
    if occt_installed():
        say(f"OpenCASCADE {version} is already installed.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The design and 3D pillar is built on OpenCASCADE {version} (LGPL, shared libraries): its source, "
            f"{download.name} ({'already downloaded' if not needed else size_text(download.size)}), is built once "
            f"on this computer.")
        say(f"Building it takes a few minutes and about 2 GB of space while it runs; afterwards about 120 MB is "
            f"kept, in {occt_folder()}.")
        if not yes:
            try:
                answer = ask(("Download and build it?" if needed else "Build it?") + " (yes or no) ").strip().lower()
            except EOFError:
                answer = ""
            if answer not in ("y", "yes"):
                say("Nothing was downloaded or built.")
                return 1
        build_tools()  # (before downloading: without them nothing can be built)
        _get(download, say)
        _build_occt(download, say)
    from ..bridges.design import bridge_library
    bridge_library()
    say("The design and 3D pillar is ready." + ("" if raylib_installed() else
        " To look at shapes in a window ('show bracket in a window'), run 'alankar install games' too."))
    return 0


# --- the security and encryption pillar: libsodium ---------------------------------------------------------------

SECURITY_PINNED = Path(__file__).parents[1] / "toolchain" / "security.toml"


@cache
def security_pinned() -> dict:
    with open(SECURITY_PINNED, "rb") as f:
        return tomllib.load(f)


def sodium_download() -> Download:
    sodium = security_pinned()["libsodium"]
    return Download(sodium["file"], sodium["url"], sodium["size"], sodium["sha256"], what=sodium["what"])


def sodium_folder() -> Path:
    """Where libsodium is unpacked: include/ and lib/libsodium.lib (ALANKAR_SODIUM chooses another)."""
    if os.environ.get("ALANKAR_SODIUM"):
        return Path(os.environ["ALANKAR_SODIUM"])
    return alankar_home() / "libsodium" / security_pinned()["libsodium"]["version"]


def sodium_installed() -> bool:
    if os.environ.get("ALANKAR_SODIUM"):
        return (sodium_folder() / "include" / "sodium.h").exists()
    marker = _marker(sodium_folder())
    return marker.exists() and marker.read_text().strip() == security_pinned()["libsodium"]["sha256"]


def _unpack_sodium(download: Download, say) -> None:
    """include/ and the 64-bit static library (built with the static C runtime, as Alankar's programs are)."""
    sodium = security_pinned()["libsodium"]
    folder = sodium_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    include = sodium["include"] + "/"
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            if entry.filename.startswith(include):
                target = work / "include" / entry.filename[len(include):]
            elif entry.filename == sodium["library"]:
                target = work / "lib" / "libsodium.lib"
            else:
                continue
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The libsodium zip has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    if not (work / "lib" / "libsodium.lib").exists():
        raise InstallError("The libsodium zip has no 64-bit static library where it should be.")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(sodium["sha256"])


def install_security(yes: bool = False, say=print, ask=input) -> int:
    download = sodium_download()
    version = security_pinned()["libsodium"]["version"]
    if sodium_installed():
        say(f"libsodium {version} is already installed.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The security and encryption pillar needs libsodium {version} (ISC licence): {download.name} "
            f"({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; only its headers and one "
                f"library (about 3 MB) are unpacked, into {sodium_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        say(f"  Unpacking libsodium into {sodium_folder()}...")
        _unpack_sodium(download, say)
    from ..bridges.security import bridge_object
    bridge_object()
    say("The security and encryption pillar is ready.")
    return 0


def main(what: str, yes: bool = False) -> int:
    installers = {"ai": install_ai, "games": install_games, "media": install_media, "design": install_design,
                  "security": install_security}
    if what not in installers:
        print(f"I don't know how to install '{what}'. Write 'alankar install ai', 'alankar install games', "
              f"'alankar install media', 'alankar install design' or 'alankar install security'.", file=sys.stderr)
        return 1
    try:
        return installers[what](yes)
    except (InstallError, BuildError) as problem:
        print(f"Install problem: {problem}", file=sys.stderr)
        return 2
    except OSError as problem:  # no internet, no room on the disk, ...
        print(f"Install problem: {problem}. Nothing that was already checked has been lost; run 'alankar install "
              f"{what}' again to carry on.", file=sys.stderr)
        return 2

"""alankar install ai: get what the AI pillar is built on, checked against the pinned values, then check the
graphics card really works. alankar install games: get raylib's source (pinned in toolchain/games.toml) and build
it once. alankar install media: get FFmpeg. alankar install design: get OpenCASCADE's source (pinned in
toolchain/design.toml) and build it once. alankar install security: get libsodium (pinned in toolchain/security.toml).
alankar install signals: get ONNX Runtime and the BirdNET+ V3.0 sound model (pinned in toolchain/signals.toml).
alankar install maps: get Natural Earth's map data (public domain; pinned in toolchain/maps.toml) and make the maps
pillar's map data from it in ~/.alankar/maps.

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
import json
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
from ..https_trust import https_context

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
    return _folder_of(libtorch_pinned())   # (2.12.1-cu132, or 2.12.1-cpu for the one built for the processor)


_linux_choice: str | None = None  # (while 'alankar install ai' runs on Linux: "libtorch_linux" or ..._cuda)


_windows_choice: str | None = None  # (while 'alankar install ai' runs on Windows: "libtorch" or "libtorch_cpu")


def libtorch_pinned() -> dict:
    """The LibTorch this system uses. On Windows [libtorch] (for NVIDIA graphics cards, with CUDA), unless only
    [libtorch_cpu] (built for the processor only, for a computer without an NVIDIA card) is installed. On Linux
    [libtorch_linux_cuda] (for NVIDIA graphics cards, with NVIDIA's libraries) once it is installed, otherwise
    [libtorch_linux] (built for the processor only)."""
    from ..platforms import on_linux
    if not on_linux():
        if _windows_choice:
            return pinned()[_windows_choice]
        cuda = pinned()["libtorch"]
        processor = pinned().get("libtorch_cpu")
        if processor and not os.environ.get("ALANKAR_LIBTORCH") and _installed_as(processor) \
                and not _installed_as(cuda):
            return processor
        return cuda
    if _linux_choice:
        return pinned()[_linux_choice]
    cuda = pinned()["libtorch_linux_cuda"]
    marker = _marker(alankar_home() / "libtorch" / f"{cuda['version']}-cu{cuda['cuda'].replace('.', '')}")
    if not os.environ.get("ALANKAR_LIBTORCH") and marker.exists() and marker.read_text().strip() == _stamp_of(cuda):
        return cuda
    return pinned()["libtorch_linux"]


def _folder_of(torch: dict) -> Path:
    built_for = f"cu{torch['cuda'].replace('.', '')}" if "cuda" in torch else torch["device"]
    return alankar_home() / "libtorch" / f"{torch['version']}-{built_for}"


def _installed_as(torch: dict) -> bool:
    """Is this LibTorch (a section of ai.toml) unpacked in its own folder, and the same one?"""
    marker = _marker(_folder_of(torch))
    return marker.exists() and marker.read_text().strip() == _stamp_of(torch)


def _stamp_of(torch: dict) -> str:
    """What an unpacked LibTorch's marker holds: its zip's SHA-256 (and, for Linux's CUDA build, those of NVIDIA's
    libraries unpacked with it), so a change to any of them unpacks it again."""
    return "\n".join([torch["sha256"], *(n["sha256"] for n in torch.get("nvidia", []))])


def nvidia_card_here() -> bool:
    """Is there an NVIDIA graphics card the driver can use (its driver library there, libcuda.so.1 on Linux and
    nvcuda.dll on Windows, and a device)?"""
    import ctypes
    try:
        driver = ctypes.CDLL("nvcuda.dll" if os.name == "nt" else "libcuda.so.1")
        count = ctypes.c_int(0)
        return driver.cuInit(0) == 0 and driver.cuDeviceGetCount(ctypes.byref(count)) == 0 and count.value > 0
    except (OSError, AttributeError):
        return False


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
    return marker.exists() and marker.read_text().strip() == _stamp_of(libtorch_pinned())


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
    torch = libtorch_pinned()
    mnist = pinned()["mnist"]
    return [Download(torch["file"], torch["url"], torch["size"], torch["sha256"], what=torch["what"]),
            *(Download("mnist-" + f["name"], f["url"], f["size"], f["sha256"], f["md5"], mnist["what"])
              for f in mnist["files"]),
            *(Download(n["file"], n["url"], n["size"], n["sha256"], what=f"NVIDIA's {n['name']} {n['version']}")
              for n in torch.get("nvidia", []))]  # (LibTorch for Linux with CUDA: NVIDIA's libraries)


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
            problem = f"its MD5 is {md5}, but its publisher gives {download.md5}"
    if problem:
        path.unlink()
        raise InstallError(f"{download.name} isn't the file Alankar expects: {problem}. I deleted it and stopped, "
                           f"so nothing was unpacked. Try again; if it happens again, the file on the server has "
                           f"changed, and {PINNED.name} needs checking before it is trusted.")


# --- downloading ------------------------------------------------------------------------------------

def _fetch(download: Download, say) -> None:
    if os.environ.get("ALANKAR_OFFLINE"):   # (installing from an offline bundle: nothing is downloaded)
        raise InstallError(f"{download.name} isn't in the offline bundle, and nothing is downloaded while installing "
                           f"from one. Make the bundle again with this version of Alankar, on a computer with "
                           f"internet.")
    part = download.cached.with_name(download.cached.name + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(download.url, headers={"User-Agent": _AGENT})
    if have:
        request.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(request, timeout=60, context=https_context()) as answer:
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
    say(f"  {download.name}: size and SHA-256 match" + (" (and the MD5 its publisher gives)." if download.md5 else "."))


# --- unpacking --------------------------------------------------------------------------------------

def _unpack_libtorch(download: Download, say) -> None:
    folder = libtorch_folder()
    if libtorch_installed():
        return
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    say(f"  Unpacking LibTorch into {folder} ({size_text(libtorch_pinned()['unpacked_size'])})...")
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
    _unpack_nvidia(work, say)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(_stamp_of(libtorch_pinned()))


def _unpack_nvidia(work: Path, say) -> None:
    """LibTorch for Linux with CUDA: NVIDIA's libraries, from their packages (wheels: zip files), into lib/ beside
    LibTorch's own (which look for them there: their RUNPATH has $ORIGIN), and each package's licence into
    licences/. Nothing else in the packages (Python files, headers) is unpacked."""
    packages = libtorch_pinned().get("nvidia", [])
    if not packages:
        return
    say(f"  Unpacking NVIDIA's libraries ({len(packages)} packages) beside it...")
    lib, licences = work / "lib", work / "licences"
    licences.mkdir(parents=True, exist_ok=True)
    for package in packages:
        with zipfile.ZipFile(cache_folder() / package["file"]) as z:
            for entry in z.infolist():
                parts = entry.filename.split("/")
                name = parts[-1]
                if entry.is_dir() or not name:
                    continue
                if len(parts) == 4 and parts[0] == "nvidia" and parts[2] == "lib" and ".so" in name:
                    target = lib / name
                    if target.exists():
                        raise InstallError(f"Two of NVIDIA's packages both have {name} in them; {PINNED.name} "
                                           f"needs checking.")
                elif "license" in name.lower() and name.lower().endswith(".txt"):
                    target = licences / f"{package['name']}.txt"
                else:
                    continue
                with z.open(entry) as source, open(target, "wb") as out:
                    shutil.copyfileobj(source, out, 1 << 22)


def _unpack_mnist(say) -> None:
    folder = mnist_folder()
    folder.mkdir(parents=True, exist_ok=True)
    for download in (d for d in downloads() if d.name.startswith("mnist-")):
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

    @property
    def processor_only(self) -> bool:
        """Is this LibTorch the one built for the processor only (LibTorch for Linux, for now)?"""
        return "build=processor" in self.text.splitlines()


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

def install_ai(yes: bool = False, say=print, ask=input, processor: bool = False) -> int:
    """On Linux it chooses which LibTorch: the one for NVIDIA graphics cards when there is a card the driver can use
    (and 'alankar install ai-for-processor' didn't ask for the processor only), otherwise the processor's."""
    global _linux_choice, _windows_choice
    from ..platforms import on_linux
    if not on_linux():
        # (Windows: the one for NVIDIA graphics cards, 3.81 GB, only where there is such a card; otherwise the one
        # built for the processor, 202 MB. Without [libtorch_cpu] pinned, the one for NVIDIA cards as before.)
        if "libtorch_cpu" not in pinned():
            return _install_ai(yes, say, ask)
        _windows_choice = "libtorch_cpu" if processor or not nvidia_card_here() else "libtorch"
        try:
            if _windows_choice == "libtorch":
                say("There is an NVIDIA graphics card here, so this is LibTorch built for NVIDIA graphics cards "
                    "('alankar install ai-for-processor' gets the smaller one for the processor only).")
            elif not processor:
                say("There is no NVIDIA graphics card here, so this is LibTorch built for the processor only: "
                    "networks train and run on the processor.")
            return _install_ai(yes, say, ask)
        finally:
            _windows_choice = None
    _linux_choice = "libtorch_linux" if processor or not nvidia_card_here() else "libtorch_linux_cuda"
    try:
        if _linux_choice == "libtorch_linux_cuda":
            say("There is an NVIDIA graphics card here, so this is LibTorch built for NVIDIA graphics cards, with "
                "NVIDIA's libraries ('alankar install ai-for-processor' gets the smaller one for the processor only).")
        return _install_ai(yes, say, ask)
    finally:
        _linux_choice = None


def _install_ai(yes: bool, say, ask) -> int:
    wanted = [d for d in downloads() if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
    if not (libtorch_installed() and mnist_installed()):
        total = sum(d.size for d in wanted)
        say("The AI pillar needs:")
        for d in downloads():
            state = "already downloaded" if d not in wanted else size_text(d.size)
            say(f"  {d.name} ({state})")
        unpacked = libtorch_pinned()["unpacked_size"] + libtorch_pinned().get("nvidia_unpacked_size", 0)
        say(f"LibTorch unpacks to {size_text(unpacked)} in {libtorch_folder()}"
            + (", NVIDIA's libraries included." if libtorch_pinned().get("nvidia") else "."))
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
        from ..platforms import on_linux
        from ..bridges.linux import in_a_release
        if on_linux() and not in_a_release():  # (from Alankar's source, before downloading: without libstdc++'s
            from ..bridges.torch.linux import libstdcxx_headers  # headers the bridge to LibTorch can't be built;
            libstdcxx_headers()                                   # a release has it prebuilt)
        for d in downloads():
            _get(d, say)
        _unpack_libtorch(downloads()[0], say)
        _unpack_mnist(say)
    else:
        say(f"LibTorch {libtorch_pinned()['version']} and the handwritten digits are already installed.")
    say("Checking the graphics card with LibTorch...")
    check = check_gpu()
    if check.processor_only:  # (LibTorch for Linux built for the processor only: no graphics card is looked for)
        if not check.right:
            say(f"Problem: LibTorch gave a wrong answer to a matrix multiply on the processor.\n{check.text}")
            return 3
        say(f"The AI pillar is ready. This LibTorch is the one built for the processor only, so networks train and "
            f"run on the processor, not on a graphics card: they work the same, just more slowly (a 1024 by 1024 "
            f"matrix multiply took {check.seconds * 1000:.1f} ms, and its answer was right).")
        return 0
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
    from ..platforms import on_linux
    if on_linux():  # (the same source, built by Zig for Linux: X11 and Wayland, OpenGL 3.3)
        from ..bridges.games import raylib_linux_library
        say("Building raylib for Linux with Zig (once; later games reuse it)...")
        library = raylib_linux_library(say)
        say(f"The graphics and games pillar is ready: {library} ({size_text(library.stat().st_size)}).")
        return 0
    from ..backend.zig_windows import use_msvc
    say(f"Building raylib with {'Microsoft' if use_msvc() else 'Zig'}'s compiler (once; later games reuse it)...")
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


def _ffmpeg_pin() -> dict:
    """FFmpeg for this system: the Windows build, or on Linux the Linux one ([ffmpeg_linux])."""
    from ..platforms import on_linux
    return media_pinned()["ffmpeg_linux" if on_linux() else "ffmpeg"]


def ffmpeg_download() -> Download:
    ffmpeg = _ffmpeg_pin()
    return Download(ffmpeg["file"], ffmpeg["url"], ffmpeg["size"], ffmpeg["sha256"], what=ffmpeg["what"])


def ffmpeg_folder() -> Path:
    """Where FFmpeg is unpacked: it has include/, lib/ and bin/ (ALANKAR_FFMPEG chooses another). On Linux:
    include/, lib/ (the five libraries) and LICENSE.txt, in a folder of its own (8.1.4-linux)."""
    if os.environ.get("ALANKAR_FFMPEG"):
        return Path(os.environ["ALANKAR_FFMPEG"])
    from ..platforms import on_linux
    return alankar_home() / "ffmpeg" / (_ffmpeg_pin()["version"] + ("-linux" if on_linux() else ""))


def ffmpeg_installed() -> bool:
    if os.environ.get("ALANKAR_FFMPEG"):
        return (ffmpeg_folder() / "include" / "libavformat" / "avformat.h").exists()
    marker = _marker(ffmpeg_folder())
    return marker.exists() and marker.read_text().strip() == _ffmpeg_pin()["sha256"]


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


LGPL_SAYS = b"LGPL version 3 or later"         # (what each library's own av..._license() gives)
NOT_LGPL = (b"--enable-gpl", b"--enable-nonfree")  # (in the configuration each library keeps inside itself)


def check_ffmpeg_is_lgpl(folder: Path) -> str:
    """FFmpeg's Linux libraries, checked before anything uses them: programs must never be linked with GPL code.
    Its LICENSE.txt must be the LGPL, and each of the five libraries must say it is LGPL and have been configured
    without --enable-gpl and --enable-nonfree. Gives what was checked (kept beside them); anything else is refused."""
    licence = (folder / "LICENSE.txt").read_text(encoding="utf-8", errors="replace") if (
        folder / "LICENSE.txt").exists() else ""
    if "GNU LESSER GENERAL PUBLIC LICENSE" not in licence[:200]:
        raise InstallError("FFmpeg's LICENSE.txt isn't the LGPL, so this isn't the LGPL build: nothing was used.")
    said = ["LICENSE.txt: GNU LESSER GENERAL PUBLIC LICENSE, Version 3"]
    for name in media_pinned()["ffmpeg_linux"]["libraries"]:
        found = sorted((folder / "lib").glob(f"lib{name}.so.*"))
        if not found:
            raise InstallError(f"FFmpeg's lib{name} isn't in {folder / 'lib'}: run 'alankar install media' again.")
        data = found[0].resolve().read_bytes()
        bad = [flag.decode() for flag in NOT_LGPL if flag in data]
        if bad or LGPL_SAYS not in data:
            raise InstallError(f"FFmpeg's lib{name} isn't LGPL only ({', '.join(bad) or 'it says no LGPL licence'}): "
                               f"programs are never linked with GPL code, so nothing was used.")
        said.append(f"lib{name}: says '{LGPL_SAYS.decode()}'; its configuration has no --enable-gpl and no "
                    f"--enable-nonfree")
    return "\n".join(said) + "\n"


def _unpack_ffmpeg_for_linux(download: Download, say) -> None:
    """include/, the five libraries a program links to (with their links: libavcodec.so.62 -> ...) and LICENSE.txt,
    checked to be LGPL only before the folder is used."""
    import tarfile
    pin = media_pinned()["ffmpeg_linux"]
    folder = ffmpeg_folder()
    top = pin["folder"] + "/"
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    libraries = tuple(f"lib/lib{name}.so" for name in pin["libraries"])
    with tarfile.open(download.cached, "r:xz") as tar:
        wanted = []
        for entry in tar.getmembers():
            inside = entry.name[len(top):] if entry.name.startswith(top) else ""
            if (inside == "LICENSE.txt" or (inside.startswith("include/") and entry.isfile())
                    or (inside.startswith(libraries) and (entry.isfile() or entry.issym()))):
                entry.name = inside
                wanted.append(entry)
        tar.extractall(work, members=wanted, filter="data")  # ('data': nothing outside the folder, no odd files)
    (work / ".alankar-lgpl-check").write_text(check_ffmpeg_is_lgpl(work))
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(pin["sha256"])


def install_media_for_linux(yes: bool = False, say=print, ask=input) -> int:
    """FFmpeg's Linux libraries (the LGPL build, never the system's own), and the media bridge built against them."""
    download = ffmpeg_download()
    version = media_pinned()["ffmpeg_linux"]["version"]
    if ffmpeg_installed():
        say(f"FFmpeg {version} for Linux is already installed.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The media pillar needs FFmpeg {version} for Linux (LGPL, shared libraries): {download.name} "
            f"({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; only its five libraries, "
                f"headers and licence are unpacked, into {ffmpeg_folder()} (about 140 MB).")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        say(f"  Unpacking FFmpeg into {ffmpeg_folder()}, and checking it is LGPL only...")
        _unpack_ffmpeg_for_linux(download, say)
    if not raylib_installed():
        say("Video is shown, and sound played, through the graphics and games pillar: run 'alankar install games' "
            "too.")
        return 0
    from ..bridges.media import linux_inputs
    linux_inputs()
    say("The media pillar is ready.")
    return 0


def install_media(yes: bool = False, say=print, ask=input) -> int:
    from ..platforms import on_linux
    if on_linux():
        return install_media_for_linux(yes, say, ask)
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
    from ..platforms import on_linux
    if on_linux():  # (OCCT built for Linux by Zig: alankar/bridges/design/linux.py)
        from ..bridges.design.linux import occt_linux_installed
        return occt_linux_installed()
    from ..bridges.design import shipped
    if shipped():   # (a Windows release: built when the release was made)
        return True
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
    from ..platforms import on_linux
    if on_linux():
        from ..bridges.design.linux import install_design_for_linux
        return install_design_for_linux(yes, say, ask)
    download = occt_download()
    version = design_pinned()["occt"]["version"]
    from ..bridges.design import shipped
    if shipped():
        say(f"OpenCASCADE {version} came with Alankar, built: there is nothing to download or build.")
    elif occt_installed():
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


def _sodium_by_microsoft() -> bool:
    """Whether Windows programs use libsodium's own build made by Microsoft's compiler (ALANKAR_TOOLCHAIN=msvc),
    rather than the one Zig builds from its source (as on Linux)."""
    from ..backend.zig_windows import use_msvc
    return use_msvc()


def sodium_folder(by_microsoft: bool | None = None) -> Path:
    """Where libsodium for Windows programs is: include/, and lib/libsodium.a built by Zig from libsodium's source
    (or, with ALANKAR_TOOLCHAIN=msvc, lib/libsodium.lib from its build for Microsoft's compiler). ALANKAR_SODIUM
    chooses another. by_microsoft: that build whatever the toolchain (the speed test's C++ program uses it)."""
    if os.environ.get("ALANKAR_SODIUM"):
        return Path(os.environ["ALANKAR_SODIUM"])
    if _sodium_by_microsoft() if by_microsoft is None else by_microsoft:
        return alankar_home() / "libsodium" / security_pinned()["libsodium"]["version"]
    return alankar_home() / "libsodium" / (security_pinned()["libsodium_source"]["version"] + "-windows-gnu")


def sodium_library() -> Path:
    return sodium_folder() / "lib" / ("libsodium.lib" if _sodium_by_microsoft() else "libsodium.a")


def sodium_installed() -> bool:
    if os.environ.get("ALANKAR_SODIUM"):
        return (sodium_folder() / "include" / "sodium.h").exists()
    marker = _marker(sodium_folder())
    if _sodium_by_microsoft():
        return marker.exists() and marker.read_text().strip() == security_pinned()["libsodium"]["sha256"]
    return marker.exists() and marker.read_text().strip() == _sodium_windows_stamp()


def _sodium_windows_stamp() -> str:
    """What the marker of libsodium built by Zig for Windows says: the source, and how it was built (so a change in
    the settings builds it again)."""
    return security_pinned()["libsodium_source"]["sha256"] + " " + SODIUM_WINDOWS_BUILD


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


def sodium_source_download() -> Download:
    sodium = security_pinned()["libsodium_source"]
    return Download(sodium["file"], sodium["url"], sodium["size"], sodium["sha256"], what=sodium["what"])


def _linux_kind() -> str:
    """The end of a library's folder built for Linux: -linux for programs linked with musl (one static file), or
    -linux-gnu for programs that use Linux's own libraries, linked with glibc (alankar/bridges/linux)."""
    from ..bridges.linux import on_glibc
    return "-linux-gnu" if on_glibc() else "-linux"


def build_for_glibc_if_needed(installed, download: "Download", build) -> bool:
    """A library built from source for Linux, for a program linked with glibc: built from the same archive as the
    musl one, which is already here and checked (nothing is downloaded), the first time one needs it. Whether it is
    ready."""
    from ..bridges.linux import on_glibc
    if installed() or not on_glibc():
        return installed()
    if not (download.cached.exists() and download.cached.stat().st_size == download.size):
        return False
    check_file(download, download.cached)
    build(download, lambda *_: None)
    return installed()


def sodium_linux_folder() -> Path:
    """Where libsodium built for Linux is: include/ and lib/libsodium.a (ALANKAR_SODIUM_LINUX chooses another)."""
    if os.environ.get("ALANKAR_SODIUM_LINUX"):
        return Path(os.environ["ALANKAR_SODIUM_LINUX"])
    return alankar_home() / "libsodium" / (security_pinned()["libsodium_source"]["version"] + _linux_kind())


def sodium_linux_installed() -> bool:
    if os.environ.get("ALANKAR_SODIUM_LINUX"):
        return (sodium_linux_folder() / "lib" / "libsodium.a").exists()
    marker = _marker(sodium_linux_folder())
    return marker.exists() and marker.read_text().strip() == security_pinned()["libsodium_source"]["sha256"]


# libsodium's own build.zig, for x86-64 Linux: what it defines, and the flags each file is built with
SODIUM_DEFINES = [
    "_GNU_SOURCE=1", "CONFIGURED=1", "DEV_MODE=1", "HAVE_ATOMIC_OPS=1", "HAVE_C11_MEMORY_FENCES=1", "HAVE_CET_H=1",
    "HAVE_GCC_MEMORY_FENCES=1", "HAVE_INLINE_ASM=1", "HAVE_INTTYPES_H=1", "HAVE_STDINT_H=1", "HAVE_TI_MODE=1",
    "NATIVE_LITTLE_ENDIAN=1", "ASM_HIDE_SYMBOL=.hidden", "TLS=_Thread_local", "HAVE_CATCHABLE_ABRT=1",
    "HAVE_CATCHABLE_SEGV=1", "HAVE_CLOCK_GETTIME=1", "HAVE_GETPID=1", "HAVE_MADVISE=1", "HAVE_MLOCK=1",
    "HAVE_MMAP=1", "HAVE_MPROTECT=1", "HAVE_NANOSLEEP=1", "HAVE_POSIX_MEMALIGN=1", "HAVE_PTHREAD_PRIO_INHERIT=1",
    "HAVE_PTHREAD=1", "HAVE_RAISE=1", "HAVE_SYSCONF=1", "HAVE_SYS_AUXV_H=1", "HAVE_SYS_MMAN_H=1",
    "HAVE_SYS_PARAM_H=1", "HAVE_SYS_RANDOM_H=1", "HAVE_WEAK_SYMBOLS=1", "HAVE_AMD64_ASM=1", "HAVE_AVX_ASM=1",
    "HAVE_CPUID=1", "HAVE_MMINTRIN_H=1", "HAVE_EMMINTRIN_H=1", "HAVE_PMMINTRIN_H=1", "HAVE_TMMINTRIN_H=1",
    "HAVE_SMMINTRIN_H=1", "HAVE_AVXINTRIN_H=1", "HAVE_AVX2INTRIN_H=1", "HAVE_AVX512FINTRIN_H=1",
    "HAVE_WMMINTRIN_H=1", "HAVE_RDRAND=1"]
# and for Windows (build.zig's .windows and x86-64 parts: no assembly there; SODIUM_STATIC, as it is linked in)
SODIUM_WINDOWS_DEFINES = [
    "CONFIGURED=1", "DEV_MODE=1", "HAVE_ATOMIC_OPS=1", "HAVE_C11_MEMORY_FENCES=1", "HAVE_CET_H=1",
    "HAVE_GCC_MEMORY_FENCES=1", "HAVE_INLINE_ASM=1", "HAVE_INTTYPES_H=1", "HAVE_STDINT_H=1", "HAVE_TI_MODE=1",
    "NATIVE_LITTLE_ENDIAN=1", "_GNU_SOURCE=1", "HAVE_RAISE=1", "HAVE_SYS_PARAM_H=1", "SODIUM_STATIC=1",
    "HAVE_CPUID=1", "HAVE_MMINTRIN_H=1", "HAVE_EMMINTRIN_H=1", "HAVE_PMMINTRIN_H=1", "HAVE_TMMINTRIN_H=1",
    "HAVE_SMMINTRIN_H=1", "HAVE_AVXINTRIN_H=1", "HAVE_AVX2INTRIN_H=1", "HAVE_AVX512FINTRIN_H=1",
    "HAVE_WMMINTRIN_H=1", "HAVE_RDRAND=1"]
# libsodium uses AVX and AVX2 (its faster encryption and password hashing) only once it has asked the processor,
# with XGETBV, whether Windows keeps AVX's registers: runtime.c asks with its two lines of inline assembly when
# HAVE_AVX_ASM is set. Set for that file only: elsewhere it would ask for assembly files Windows' build doesn't have.
# Without it, AVX2 is never used: encrypting took 19% and storing a password 36% longer than libsodium's own build.
SODIUM_WINDOWS_FILE_DEFINES = {"runtime.c": ["HAVE_AVX_ASM=1"]}
SODIUM_WINDOWS_BUILD = "windows-2"   # (in the marker: a new value builds libsodium for Windows again)
SODIUM_FLAGS =["-O3", "-fno-sanitize=all", "-fvisibility=hidden", "-fno-strict-aliasing", "-fno-strict-overflow",
                "-fwrapv", "-flax-vector-conversions", "-Werror=vla"]


def _build_sodium_for_linux(download: Download, say) -> None:
    """libsodium for x86-64 Linux (musl, or glibc: zig_target)."""
    from ..bridges.linux import zig_target
    _build_sodium(download, say, sodium_linux_folder(), zig_target(), "Linux", SODIUM_DEFINES)


def _build_sodium_for_windows(download: Download, say) -> None:
    """libsodium for Windows programs linked by Zig (MinGW-w64, the UCRT), as libsodium's build.zig builds it
    there: its own C code, no assembly."""
    from ..backend.zig_windows import TARGET
    _build_sodium(download, say, sodium_folder(), TARGET, "Windows", SODIUM_WINDOWS_DEFINES,
                  file_defines=SODIUM_WINDOWS_FILE_DEFINES, stamp=_sodium_windows_stamp())


def _build_sodium(download: Download, say, folder: Path, zig_target_name: str, system: str, defines: list,
                  file_defines: dict | None = None, stamp: str | None = None, extra_flags: list | None = None) -> None:
    """src/libsodium from the archive (and the version header libsodium's build.zig uses), each .c (and, where
    its build uses them, .S) built by Zig for this target, and all of them put into lib/libsodium.a, with include/
    beside it. file_defines: more settings for the files so named. stamp: what the marker says (else the source's
    fingerprint). extra_flags: more for every file (-fPIC, for a shared library)."""
    import subprocess
    import tarfile
    from concurrent.futures import ThreadPoolExecutor
    from ..bridges.linux import zig
    sodium = security_pinned()["libsodium_source"]
    work = folder.with_name(folder.name + ".building")
    if work.exists():
        shutil.rmtree(work)
    source = work / "source"
    source.mkdir(parents=True)
    prefix = sodium["folder"] + "/"
    with tarfile.open(download.cached, "r:gz") as archive:
        for entry in archive.getmembers():
            if entry.name == sodium["version_header"]:
                target = source / "include" / "sodium" / "version.h"
            elif entry.name.startswith(prefix):
                target = source / entry.name[len(prefix):]
            else:
                continue
            if not entry.isfile():
                continue
            if not target.resolve().is_relative_to(source.resolve()):  # (a name that would climb out)
                raise InstallError(f"The libsodium archive has an unsafe name in it: {entry.name}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(entry) as data, open(target, "wb") as out:
                shutil.copyfileobj(data, out, 1 << 22)
    assembly = "HAVE_AMD64_ASM=1" in defines   # (libsodium's .S files: only where its build uses them)
    pieces = sorted(p for p in source.rglob("*") if p.suffix == ".c" or (assembly and p.suffix == ".S"))
    if not pieces or not (source / "include" / "sodium.h").exists():
        raise InstallError("The libsodium archive doesn't have its source where it should be.")
    say(f"  Building libsodium for {system} with Zig ({len(pieces)} files)...")
    objects = work / "objects"
    objects.mkdir()
    flags = ["-target", zig_target_name, *SODIUM_FLAGS, *(extra_flags or []), *(f"-D{d}" for d in defines),
             f"-I{source / 'include' / 'sodium'}", f"-I{source / 'include'}"]

    def build(numbered):
        number, piece = numbered
        made = objects / f"{number:04d}-{piece.stem}.o"
        own = [f"-D{d}" for d in (file_defines or {}).get(piece.name, [])]
        done = subprocess.run([*zig(), "cc", *flags, *own, "-c", str(piece), "-o", str(made)], capture_output=True,
                              text=True)
        if done.returncode != 0:
            raise InstallError(f"Zig couldn't build libsodium's {piece.relative_to(source)}:\n"
                               f"{done.stdout}{done.stderr}".strip())
        return made

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        made = list(pool.map(build, enumerate(pieces)))
    (work / "lib").mkdir()
    done = subprocess.run([*zig(), "ar", "rcs", str(work / "lib" / "libsodium.a"), *map(str, made)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise InstallError(f"Zig couldn't put libsodium together: {done.stdout}{done.stderr}".strip())
    shutil.copytree(source / "include", work / "include")
    shutil.rmtree(source)
    shutil.rmtree(objects)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(stamp or sodium["sha256"])


def security_ready() -> bool:
    """Is libsodium ready for programs built on this computer (the MSVC build on Windows, the one built from source
    on Linux)?"""
    from ..platforms import on_linux
    return sodium_linux_installed() if on_linux() else sodium_installed()


def install_security_for_linux(yes: bool = False, say=print, ask=input) -> int:
    """libsodium for programs built for Linux: its source release, built by Zig (on Linux, or on Windows for
    'alankar build for linux')."""
    download = sodium_source_download()
    version = security_pinned()["libsodium_source"]["version"]
    if sodium_linux_installed():
        say(f"libsodium {version} for Linux is already built.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The security and encryption pillar needs libsodium {version} (ISC licence), built for Linux from its "
            f"source: {download.name} ({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; it is built by Zig into one "
                f"library (about 4 MB), in {sodium_linux_folder()}. Nothing is installed anywhere else.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        _build_sodium_for_linux(download, say)
    from ..bridges.security import linux_inputs
    linux_inputs()
    say("The security and encryption pillar is ready for Linux.")
    return 0


def _install_security_with_zig(yes: bool = False, say=print, ask=input) -> int:
    """libsodium for Windows programs: its source release, built by Zig (as on Linux)."""
    download = sodium_source_download()
    version = security_pinned()["libsodium_source"]["version"]
    if sodium_installed():
        say(f"libsodium {version} is already built.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"The security and encryption pillar needs libsodium {version} (ISC licence), built from its source: "
            f"{download.name} ({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; it is built by Zig into one "
                f"library (about 4 MB), in {sodium_folder()}. Nothing is installed anywhere else.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        _build_sodium_for_windows(download, say)
    from ..bridges.security import bridge_object
    bridge_object()
    say("The security and encryption pillar is ready.")
    return 0


def install_security(yes: bool = False, say=print, ask=input) -> int:
    from ..platforms import on_linux
    if on_linux():
        return install_security_for_linux(yes, say, ask)
    if not _sodium_by_microsoft():
        return _install_security_with_zig(yes, say, ask)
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


# --- the records pillar, for Linux: SQLite, built into the program ---------------------------------------------

RECORDS_PINNED = Path(__file__).parents[1] / "toolchain" / "records.toml"


@cache
def records_pinned() -> dict:
    with open(RECORDS_PINNED, "rb") as f:
        return tomllib.load(f)


def sqlite_download() -> Download:
    lite = records_pinned()["sqlite"]
    return Download(lite["file"], lite["url"], lite["size"], lite["sha256"], what=lite["what"])


def sqlite_folder() -> Path:
    """Where SQLite's amalgamation is unpacked: sqlite3.c and sqlite3.h (ALANKAR_SQLITE chooses another)."""
    if os.environ.get("ALANKAR_SQLITE"):
        return Path(os.environ["ALANKAR_SQLITE"])
    return alankar_home() / "sqlite" / records_pinned()["sqlite"]["version"]


def sqlite_installed() -> bool:
    if os.environ.get("ALANKAR_SQLITE"):
        return (sqlite_folder() / "sqlite3.c").exists()
    marker = _marker(sqlite_folder())
    return marker.exists() and marker.read_text().strip() == records_pinned()["sqlite"]["sha256"]


def _unpack_sqlite(download: Download) -> None:
    """sqlite3.c and sqlite3.h, after the archive's SHA3-256 (the hash sqlite.org publishes) is checked too."""
    lite = records_pinned()["sqlite"]
    made = hashlib.sha3_256()
    with open(download.cached, "rb") as f:
        for part in iter(lambda: f.read(1 << 22), b""):
            made.update(part)
    if made.hexdigest() != lite["sha3_256"]:
        raise InstallError(f"{download.name}'s SHA3-256 isn't the one sqlite.org publishes; nothing was unpacked.")
    folder = sqlite_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with zipfile.ZipFile(download.cached) as z:
        for name, target in ((lite["source"], "sqlite3.c"), (lite["header"], "sqlite3.h")):
            with z.open(name) as source, open(work / target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(lite["sha256"])


def install_records(yes: bool = False, say=print, ask=input) -> int:
    """SQLite's source, for programs built for Linux that keep their records in SQLite (on Windows, programs use
    Windows' own winsqlite3.dll: this is only for building for Linux)."""
    download = sqlite_download()
    version = records_pinned()["sqlite"]["version"]
    if sqlite_installed():
        say(f"SQLite {version} is already here.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"Programs built for Linux keep records in SQLite with SQLite {version} (public domain) built in: "
            f"{download.name} ({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; its two files (about 10 MB) "
                f"are unpacked into {sqlite_folder()}. Nothing is installed anywhere else.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        _unpack_sqlite(download)
    from ..bridges.database import sqlite_object
    sqlite_object()
    say("Keeping records in SQLite is ready for programs built for Linux.")
    return 0


# --- the internet, for Linux: Mbed TLS, built into the program -------------------------------------------------

INTERNET_PINNED = Path(__file__).parents[1] / "toolchain" / "internet.toml"


@cache
def internet_pinned() -> dict:
    with open(INTERNET_PINNED, "rb") as f:
        return tomllib.load(f)


def mbedtls_download() -> Download:
    tls = internet_pinned()["mbedtls"]
    return Download(tls["file"], tls["url"], tls["size"], tls["sha256"], what=tls["what"])


def mbedtls_folder() -> Path:
    """Where Mbed TLS built for Linux is: include/ and lib/libmbedtls.a (ALANKAR_MBEDTLS chooses another)."""
    if os.environ.get("ALANKAR_MBEDTLS"):
        return Path(os.environ["ALANKAR_MBEDTLS"])
    return alankar_home() / "mbedtls" / (internet_pinned()["mbedtls"]["version"] + _linux_kind())


def mbedtls_installed() -> bool:
    if os.environ.get("ALANKAR_MBEDTLS"):
        return (mbedtls_folder() / "lib" / "libmbedtls.a").exists()
    marker = _marker(mbedtls_folder())
    return marker.exists() and marker.read_text().strip() == internet_pinned()["mbedtls"]["sha256"]


def mbedtls_flags() -> list[str]:
    """How Mbed TLS (and anything that includes its headers) is built: with Alankar's settings on top of its own."""
    from ..bridges.internet import HERE as INTERNET
    return ["-O2", "-fno-sanitize=all", f"-I{INTERNET}", '-DMBEDTLS_USER_CONFIG_FILE="alankar_mbedtls.h"']


def _build_mbedtls_for_linux(download: Download, say) -> None:
    """library/ and include/ from the archive, each library .c built by Zig for x86-64 Linux, and all of them put
    into lib/libmbedtls.a (TLS, X.509 and the cryptography together), with include/ beside it."""
    import tarfile
    from concurrent.futures import ThreadPoolExecutor
    from ..bridges.linux import zig, zig_target
    tls = internet_pinned()["mbedtls"]
    folder = mbedtls_folder()
    work = folder.with_name(folder.name + ".building")
    if work.exists():
        shutil.rmtree(work)
    source = work / "source"
    source.mkdir(parents=True)
    wanted = {tls["library"] + "/": source / "library", tls["include"] + "/": source / "include"}
    with tarfile.open(download.cached, "r:bz2") as archive:
        for entry in archive.getmembers():
            for prefix, into in wanted.items():
                if entry.name.startswith(prefix) and entry.isfile():
                    target = into / entry.name[len(prefix):]
                    if not target.resolve().is_relative_to(source.resolve()):  # (a name that would climb out)
                        raise InstallError(f"The Mbed TLS archive has an unsafe name in it: {entry.name}.")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(entry) as data, open(target, "wb") as out:
                        shutil.copyfileobj(data, out, 1 << 22)
    pieces = sorted((source / "library").glob("*.c"))
    if not pieces or not (source / "include" / "mbedtls" / "ssl.h").exists():
        raise InstallError("The Mbed TLS archive doesn't have its source where it should be.")
    say(f"  Building Mbed TLS for Linux with Zig ({len(pieces)} files)...")
    objects = work / "objects"
    objects.mkdir()
    flags = ["-target", zig_target(), *mbedtls_flags(), f"-I{source / 'include'}", f"-I{source / 'library'}"]

    def build(piece):
        made = objects / (piece.stem + ".o")
        done = subprocess.run([*zig(), "cc", *flags, "-c", str(piece), "-o", str(made)], capture_output=True,
                              text=True)
        if done.returncode != 0:
            raise InstallError(f"Zig couldn't build Mbed TLS's {piece.name}:\n{done.stdout}{done.stderr}".strip())
        return made

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        made = list(pool.map(build, pieces))
    (work / "lib").mkdir()
    done = subprocess.run([*zig(), "ar", "rcs", str(work / "lib" / "libmbedtls.a"), *map(str, made)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise InstallError(f"Zig couldn't put Mbed TLS together: {done.stdout}{done.stderr}".strip())
    shutil.copytree(source / "include", work / "include")
    shutil.rmtree(source)
    shutil.rmtree(objects)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(tls["sha256"])


def install_internet_for_linux(yes: bool = False, say=print, ask=input) -> int:
    """Mbed TLS for programs built for Linux that use the internet: its source release, built by Zig (on Linux, or
    on Windows for 'alankar build for linux'). On Windows, programs use Windows' own WinINet and WinHTTP."""
    download = mbedtls_download()
    version = internet_pinned()["mbedtls"]["version"]
    if mbedtls_installed():
        say(f"Mbed TLS {version} for Linux is already built.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"Programs built for Linux reach the internet through Mbed TLS {version} (Apache-2.0), built in from "
            f"its source: {download.name} ({'already downloaded' if not needed else size_text(download.size)}).")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; it is built by Zig into one "
                f"library (about 3 MB), in {mbedtls_folder()}. Nothing is installed anywhere else.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        _build_mbedtls_for_linux(download, say)
    from ..bridges.internet import linux_inputs
    linux_inputs()
    say("The internet is ready for programs built for Linux.")
    return 0


def install_internet(yes: bool = False, say=print, ask=input) -> int:
    from ..platforms import on_linux
    if not on_linux():
        say("On Windows, programs reach the internet through Windows itself: there is nothing to install. (To build "
            "programs for Linux here, run 'alankar install internet-for-linux'.)")
        return 0
    return install_internet_for_linux(yes, say, ask)


# --- the signals pillar: ONNX Runtime and the BirdNET+ V3.0 sound model ---------------------------------------------

SIGNALS_PINNED = Path(__file__).parents[1] / "toolchain" / "signals.toml"


@cache
def signals_pinned() -> dict:
    with open(SIGNALS_PINNED, "rb") as f:
        return tomllib.load(f)


def onnxruntime_download() -> Download:
    ort = signals_pinned()["onnxruntime"]
    return Download(ort["file"], ort["url"], ort["size"], ort["sha256"], what=ort["what"])


def sound_model_downloads() -> list[Download]:
    model = signals_pinned()["birdnet"]
    return [Download(f"birdnet-{model['version']}-{f['name']}", f["url"], f["size"], f["sha256"], f["md5"],
                     model["what"]) for f in model["files"]]


def onnxruntime_folder() -> Path:
    """Where ONNX Runtime is unpacked: include/, lib/onnxruntime.lib, bin/onnxruntime.dll and its notices
    (ALANKAR_ONNXRUNTIME chooses another)."""
    if os.environ.get("ALANKAR_ONNXRUNTIME"):
        return Path(os.environ["ALANKAR_ONNXRUNTIME"])
    return alankar_home() / "onnxruntime" / signals_pinned()["onnxruntime"]["version"]


def sound_model_folder() -> Path:
    """Where the sound model is kept: model.onnx, labels.txt (made from its labels file), its licence, the team's
    acceptable-use guidance and a NOTICE crediting it."""
    return alankar_home() / "signals" / f"birdnet-{signals_pinned()['birdnet']['version']}"


def onnxruntime_installed() -> bool:
    if os.environ.get("ALANKAR_ONNXRUNTIME"):
        return (onnxruntime_folder() / "include" / "onnxruntime_c_api.h").exists()
    marker = _marker(onnxruntime_folder())
    return marker.exists() and marker.read_text().strip() == signals_pinned()["onnxruntime"]["sha256"]


def sound_model_installed() -> bool:
    marker = _marker(sound_model_folder())
    return marker.exists() and marker.read_text().strip() == signals_pinned()["birdnet"]["files"][0]["sha256"]


def signals_installed() -> bool:
    return onnxruntime_ready() and sound_model_installed()


def _unpack_onnxruntime(download: Download, say) -> None:
    """include/, the 64-bit onnxruntime.dll and its import library, and the notices (not the other platforms)."""
    ort = signals_pinned()["onnxruntime"]
    folder = onnxruntime_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    include = ort["include"] + "/"
    wanted = {ort["dll"]: "bin/onnxruntime.dll", ort["library"]: "lib/onnxruntime.lib",
              **{name: name for name in ort["notices"]}}
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            if entry.filename.startswith(include):
                target = work / "include" / entry.filename[len(include):]
            elif entry.filename in wanted:
                target = work / wanted.pop(entry.filename)
            else:
                continue
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The ONNX Runtime package has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    if wanted:
        raise InstallError(f"The ONNX Runtime package is missing {', '.join(sorted(wanted))}.")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(ort["sha256"])


# ONNX Runtime for Linux: the same NuGet package holds runtimes/linux-x64/native/libonnxruntime.so (built for glibc
# 2.28 or newer; its own name, its SONAME, is libonnxruntime.so.1, which is what a program linked with it looks for)
ONNXRUNTIME_LINUX_LIBRARY = "runtimes/linux-x64/native/libonnxruntime.so"
ONNXRUNTIME_LINUX_SONAME = "libonnxruntime.so.1"


def onnxruntime_linux_folder() -> Path:
    """Where ONNX Runtime for Linux (x86-64, glibc) is unpacked: include/, lib/libonnxruntime.so.1 (with
    lib/libonnxruntime.so, the name the linker looks for), LICENSE and ThirdPartyNotices.txt
    (ALANKAR_ONNXRUNTIME_LINUX chooses another)."""
    if os.environ.get("ALANKAR_ONNXRUNTIME_LINUX"):
        return Path(os.environ["ALANKAR_ONNXRUNTIME_LINUX"])
    return alankar_home() / "onnxruntime" / (signals_pinned()["onnxruntime"]["version"] + "-linux")


def onnxruntime_linux_installed() -> bool:
    if os.environ.get("ALANKAR_ONNXRUNTIME_LINUX"):
        return (onnxruntime_linux_folder() / "lib" / ONNXRUNTIME_LINUX_SONAME).exists()
    marker = _marker(onnxruntime_linux_folder())
    return marker.exists() and marker.read_text().strip() == signals_pinned()["onnxruntime"]["sha256"]


def onnxruntime_ready() -> bool:
    """ONNX Runtime for this system: for Linux on Linux, otherwise for Windows."""
    from ..platforms import on_linux
    return onnxruntime_linux_installed() if on_linux() else onnxruntime_installed()


def _unpack_onnxruntime_linux(download: Download, say) -> None:
    """include/, the x86-64 Linux libonnxruntime.so (as lib/libonnxruntime.so.1, its SONAME, and lib/libonnxruntime.so
    beside it for the linker) and the notices: nothing else from the package."""
    ort = signals_pinned()["onnxruntime"]
    folder = onnxruntime_linux_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    include = ort["include"] + "/"
    wanted = {ONNXRUNTIME_LINUX_LIBRARY: f"lib/{ONNXRUNTIME_LINUX_SONAME}", **{name: name for name in ort["notices"]}}
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            if entry.filename.startswith(include):
                target = work / "include" / entry.filename[len(include):]
            elif entry.filename in wanted:
                target = work / wanted.pop(entry.filename)
            else:
                continue
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The ONNX Runtime package has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    if wanted:
        raise InstallError(f"The ONNX Runtime package is missing {', '.join(sorted(wanted))}.")
    library = work / "lib" / ONNXRUNTIME_LINUX_SONAME
    if library.read_bytes()[:4] != b"\x7fELF":
        raise InstallError("The ONNX Runtime package's Linux library isn't a Linux library.")
    library.chmod(0o755)
    try:
        (work / "lib" / "libonnxruntime.so").symlink_to(ONNXRUNTIME_LINUX_SONAME)
    except OSError:  # (a disk without symbolic links: a copy)
        shutil.copyfile(library, work / "lib" / "libonnxruntime.so")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(ort["sha256"])


def install_onnxruntime_for_linux(say=print) -> None:
    """ONNX Runtime for Linux, from the pinned package (the one already in the cache, when its size and SHA-256
    match, otherwise downloaded and checked): for the vision, signals and speech pillars' 'alankar install' on
    Linux, which say what they download first."""
    if onnxruntime_linux_installed():
        return
    download = onnxruntime_download()
    _get(download, say)
    say(f"  Unpacking ONNX Runtime for Linux into {onnxruntime_linux_folder()}...")
    _unpack_onnxruntime_linux(download, say)


def _onnxruntime_kept() -> str:
    """What is kept of ONNX Runtime's package on this system (for the installers' words)."""
    from ..platforms import on_linux
    return ("x86-64 Linux library (about 35 MB)" if on_linux() else "64-bit Windows files (about 22 MB)")


def _onnxruntime_file() -> str:
    """ONNX Runtime's library beside a program on this system (for the notices)."""
    from ..platforms import on_linux
    return ONNXRUNTIME_LINUX_SONAME if on_linux() else "onnxruntime.dll"


def _unpack_onnxruntime_here(say) -> None:
    """ONNX Runtime for this system, from the package already in the cache (when it isn't unpacked yet)."""
    from ..platforms import on_linux
    if on_linux():
        if not onnxruntime_linux_installed():  # (the package was checked when it was fetched, just before)
            say(f"  Unpacking ONNX Runtime for Linux into {onnxruntime_linux_folder()}...")
            _unpack_onnxruntime_linux(onnxruntime_download(), say)
    elif not onnxruntime_installed():
        say(f"  Unpacking ONNX Runtime into {onnxruntime_folder()}...")
        _unpack_onnxruntime(onnxruntime_download(), say)


NOTICE = """Powered by BirdNET

The sounds this program names are named by BirdNET+ V3.0 (version {version}), a trained model made by The BirdNET
Team at the K. Lisa Yang Center for Conservation Bioacoustics (Cornell Lab of Ornithology) and Chemnitz University
of Technology: {record} (DOI {doi}).

model.onnx is BirdNET+_V3.0_Global_12K_FP16_pruned.onnx, unchanged. labels.txt is made from
BirdNET+_V3.0_Global_12K_Labels.csv: for each of the model's scores, in order, its scientific name, its English
name and its taxon group, separated by tabs. The model weights are licensed under the Apache License 2.0
(MODEL_LICENSE.txt). ACCEPTABLE_USE.txt is the BirdNET team's guidance on using them responsibly.

This program is not made or endorsed by the BirdNET team.

Citation: {citation}

The model is run by ONNX Runtime {ort_version} ({ort_file}), Copyright (c) Microsoft Corporation, under the MIT
licence (ONNXRUNTIME-LICENSE.txt, with ONNXRUNTIME-ThirdPartyNotices.txt).
"""


def _make_sound_model(say) -> None:
    """The model, a short labels file made from its labels, its licence and guidance, and a NOTICE."""
    import csv
    model = signals_pinned()["birdnet"]
    folder = sound_model_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    downloads = {d.name.removeprefix(f"birdnet-{model['version']}-"): d for d in sound_model_downloads()}
    shutil.copyfile(downloads[model["model"]].cached, work / "model.onnx")
    for name in ("MODEL_LICENSE.txt", "ACCEPTABLE_USE.txt"):
        shutil.copyfile(downloads[name].cached, work / name)
    with open(downloads[model["labels"]].cached, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if [int(row["ix"]) for row in rows] != list(range(len(rows))):
        raise InstallError("The sound model's labels aren't in the order of its scores.")
    with open(work / "labels.txt", "w", encoding="utf-8", newline="\n") as out:
        for row in rows:
            fields = [row["scientific_name"], row["common_name_en"] or row["common_name"], row["taxon_group"]]
            if any("\t" in f or "\n" in f for f in fields):
                raise InstallError(f"A sound model label has a tab or a new line in it: {fields}.")
            out.write("\t".join(fields) + "\n")
    (work / "NOTICE.txt").write_text(NOTICE.format(ort_version=signals_pinned()["onnxruntime"]["version"],
                                                   ort_file=_onnxruntime_file(), **model), encoding="utf-8")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(model["files"][0]["sha256"])
    say(f"  The sound model names {len(rows):,} kinds of sound "
        f"({sum(row['taxon_group'] == 'Aves' for row in rows):,} of them birds).")


def install_signals(yes: bool = False, say=print, ask=input) -> int:
    ort, model = signals_pinned()["onnxruntime"], signals_pinned()["birdnet"]
    if signals_installed():
        say(f"ONNX Runtime {ort['version']} and the BirdNET+ V3.0 sound model are already installed.")
    else:
        downloads = ([] if onnxruntime_ready() else [onnxruntime_download()]) + \
            ([] if sound_model_installed() else sound_model_downloads())
        needed = [d for d in downloads if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
        say("Recording, frequencies and events need nothing more. Naming what is heard ('the birds in clip') "
            "needs:")
        say(f"  ONNX Runtime {ort['version']} (MIT licence, Microsoft), from its NuGet package: only the "
            f"{_onnxruntime_kept()} are kept.")
        say(f"  BirdNET+ V3.0 (version {model['version']}, Apache License 2.0, by The BirdNET Team), the 72 MB "
            f"model, its labels, its licence and its acceptable-use guidance.")
        if needed:
            total = sum(d.size for d in needed)
            say(f"That is {size_text(total)} to download into {cache_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        for download in downloads:
            _get(download, say)
        _unpack_onnxruntime_here(say)
        if not sound_model_installed():
            say(f"  Putting the sound model in {sound_model_folder()}...")
            _make_sound_model(say)
    from ..bridges.signals import classify_object
    classify_object()
    say("The signals pillar can name what it hears. Powered by BirdNET: please read "
        f"{sound_model_folder() / 'ACCEPTABLE_USE.txt'}.")
    return 0


# --- the healthcare pillar's sample scan: the TAM-ARa phantom's CT (CC BY 4.0) -----------------------------------------

HEALTHCARE_PINNED = Path(__file__).parents[1] / "toolchain" / "healthcare.toml"

SAMPLE_NOTICE = """The TAM-ARa phantom: CT, supine

A CT scan of the TAM-ARa dynamic anthropomorphic phantom, a model of a body made for testing scanners (not a
person), from Zenodo record 18927128 (TAM-ARa-CT-Supine.zip, 42,462,485 bytes, MD5
f35aa1b22fbe8bf6601f79a416079ba0, SHA-256 c3716effb84b619c68c4ef75f935c02887dbb726ee07c1755712aa7483173d54).

Licence: Creative Commons Attribution 4.0 International (CC BY 4.0),
https://creativecommons.org/licenses/by/4.0/. It is used here unchanged.

Cite it as:
Bakhtiari Moghaddam. (2026). DICOM Dataset of the TAM-ARa Dynamic Anthropomorphic Phantom: CT and CBCT
Acquisitions in Supine and Upright Positions [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.18927128

Alankar is an educational tool, not a medical device.
"""  # (the same text healthcare_sample.c writes: a test checks they agree)


@cache
def healthcare_pinned() -> dict:
    with open(HEALTHCARE_PINNED, "rb") as f:
        return tomllib.load(f)


def sample_download() -> Download:
    sample = healthcare_pinned()["sample"]
    return Download(sample["file"], sample["url"], sample["size"], sample["sha256"], sample["md5"], sample["what"])


def sample_folder() -> Path:
    """Where the sample scan is unpacked: ALANKAR_HOME/cache/TAM-ARa-CT-Supine (as 'the sample scan' looks)."""
    return cache_folder() / healthcare_pinned()["sample"]["name"]


def sample_installed() -> bool:
    marker = _marker(sample_folder())
    return marker.exists() and marker.read_text().strip() == healthcare_pinned()["sample"]["sha256"]


def _unpack_sample(download: Download) -> None:
    """Its DICOM files, into sample_folder(), then its NOTICE.txt and the marker (last)."""
    sample = healthcare_pinned()["sample"]
    folder = sample_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    top = sample["name"] + "/"
    slices = 0
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            if not entry.filename.startswith(top):
                raise InstallError(f"The sample scan has a file outside its folder: {entry.filename}.")
            target = work / entry.filename[len(top):]
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The sample scan has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
            slices += target.suffix.lower() == ".dcm"
    if slices != sample["slices"]:
        raise InstallError(f"The sample scan should have {sample['slices']} slices, but has {slices}.")
    (work / "NOTICE.txt").write_bytes(SAMPLE_NOTICE.encode("utf-8"))
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(sample["sha256"] + "\n")


def install_sample(yes: bool = False, say=print, ask=input) -> int:
    """alankar install --sample: the healthcare pillar's sample scan, on purpose (a program that says 'the sample
    scan' fetches it too, after asking)."""
    sample = healthcare_pinned()["sample"]
    download = sample_download()
    if sample_installed():
        say(f"The sample scan is already in {sample_folder()}.")
        return 0
    needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
    say(f"The healthcare pillar's sample scan: {sample['what']}.")
    say(f"  Size:    {download.size / 2 ** 20:.1f} MiB ({download.size:,} bytes), from Zenodo: "
        f"https://doi.org/{sample['doi']}")
    say(f"  Licence: {sample['licence']}")
    say(f"  Kept in: {sample_folder()} (it works offline after this)")
    if needed and not yes:
        try:
            answer = ask("Download it? (yes or no) ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            say("Nothing was downloaded.")
            return 1
    _get(download, say)
    say("  Checked: its size, MD5 and SHA-256 match. Unpacking...")
    _unpack_sample(download)
    say(f"The sample scan is ready: 'scan is the sample scan' reads it. Cite it as: {sample['citation']}")
    return 0


# --- the images and vision pillar: faces, things and text (OpenCV Zoo models, run by ONNX Runtime) ---------------

VISION_PINNED = Path(__file__).parents[1] / "toolchain" / "vision.toml"
VISION_MODELS = ("faces", "things", "text", "reading")


@cache
def vision_pinned() -> dict:
    with open(VISION_PINNED, "rb") as f:
        return tomllib.load(f)


def vision_downloads(small: bool = False) -> list[Download]:
    """Each model (its full or its small, int8, version) and its repository's licence, at the pinned commit."""
    found = []
    for name in VISION_MODELS:
        model = vision_pinned()[name]
        base = f"https://huggingface.co/{model['repository']}/resolve/{model['commit']}"
        prefix = "small_" if small else ""
        file = model[prefix + "file"]
        found.append(Download(f"vision-{file}", f"{base}/{file}", model[prefix + "size"], model[prefix + "sha256"],
                              what=model["what"]))
        found.append(Download(f"vision-{name}-LICENSE-{model['commit'][:12]}", f"{base}/LICENSE",
                              model["licence_size"], model["licence_sha256"], what=f"{model['what']}: its licence"))
    return found


def vision_folder() -> Path:
    """Where the vision models are kept: faces.onnx, things.onnx, text.onnx, reading.onnx, their licences, the
    characters the reader knows and a NOTICE (ALANKAR_VISION chooses another folder)."""
    if os.environ.get("ALANKAR_VISION"):
        return Path(os.environ["ALANKAR_VISION"])
    return alankar_home() / "vision"


def _vision_fingerprint(small: bool) -> str:
    prefix = "small_" if small else ""
    return " ".join(vision_pinned()[name][prefix + "sha256"] for name in VISION_MODELS)


def vision_models_installed() -> bool:
    if os.environ.get("ALANKAR_VISION"):
        return all((vision_folder() / f"{name}.onnx").exists() for name in VISION_MODELS)
    marker = _marker(vision_folder())
    return marker.exists() and marker.read_text().strip() in (_vision_fingerprint(False), _vision_fingerprint(True))


def vision_installed() -> bool:
    return onnxruntime_ready() and vision_models_installed()


def vision_is_small() -> bool:
    marker = _marker(vision_folder())
    return marker.exists() and marker.read_text().strip() == _vision_fingerprint(True)


VISION_NOTICE = """The trained models this program uses to find faces, things and text

They come from the OpenCV Zoo (github.com/opencv/opencv_zoo), unchanged{small}:

faces.onnx    YuNet (2023mar), {faces_file}: MIT licence (faces-LICENSE.txt). It finds faces and says where they
              are; nothing in Alankar recognises who a person is.
things.onnx   YOLOX-S (2022nov), {things_file}: Apache License 2.0 (things-LICENSE.txt). It finds and names 80 kinds
              of everyday thing (the COCO dataset's).
text.onnx     PP-OCRv3's text detector (2023may, English), {text_file}: Apache License 2.0 (text-LICENSE.txt),
              copyright the PaddlePaddle Authors.
reading.onnx  CRNN, {reading_file}: Apache License 2.0 (reading-LICENSE.txt). characters.txt lists the characters
              it reads, in the order of its scores.

They were trained on public research datasets whose own terms are stricter than the models' licences (YuNet on
WIDER FACE; YOLOX on COCO, whose pictures carry their Flickr licences). Neither dataset is part of this program.

The models are run by ONNX Runtime {ort_version} ({ort_file}), Copyright (c) Microsoft Corporation, under the MIT
licence (ONNXRUNTIME-LICENSE.txt, with ONNXRUNTIME-ThirdPartyNotices.txt).
"""


def _make_vision_models(small: bool, say) -> None:
    folder = vision_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    got = {d.name: d for d in vision_downloads(small)}
    prefix = "small_" if small else ""
    names = {}
    for name in VISION_MODELS:
        model = vision_pinned()[name]
        names[f"{name}_file"] = model[prefix + "file"]
        shutil.copyfile(got[f"vision-{model[prefix + 'file']}"].cached, work / f"{name}.onnx")
        shutil.copyfile(got[f"vision-{name}-LICENSE-{model['commit'][:12]}"].cached, work / f"{name}-LICENSE.txt")
    characters = vision_pinned()["reading"]["characters"]
    if len(characters) != 94:
        raise InstallError("The text reader's list of characters isn't the 94 it should be.")
    (work / "characters.txt").write_text(characters, encoding="utf-8", newline="")
    (work / "NOTICE.txt").write_text(VISION_NOTICE.format(
        small=" (their smaller int8 versions)" if small else "",
        ort_version=signals_pinned()["onnxruntime"]["version"], ort_file=_onnxruntime_file(), **names),
        encoding="utf-8")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(_vision_fingerprint(small))


def install_vision(yes: bool = False, say=print, ask=input, small: bool = False) -> int:
    ort = signals_pinned()["onnxruntime"]
    kind = "smaller (int8) " if small else ""
    if vision_installed() and vision_is_small() == small:
        say(f"The {kind}vision models and ONNX Runtime {ort['version']} are already installed.")
    else:
        models = vision_downloads(small)
        downloads = ([] if onnxruntime_ready() else [onnxruntime_download()]) + models
        needed = [d for d in downloads if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
        say("Opening, resizing, cropping, rotating, filtering and saving pictures need nothing more. Finding faces, "
            f"things and text needs four {kind}trained models from the OpenCV Zoo:")
        for name in VISION_MODELS:
            model = vision_pinned()[name]
            size = model[("small_" if small else "") + "size"]
            say(f"  {model['what']}: {size_text(size)}, {model['licence']}")
        if not onnxruntime_ready():
            say(f"  and ONNX Runtime {ort['version']} (MIT licence, Microsoft), which runs them: only the "
                f"{_onnxruntime_kept()} are kept.")
        say("  (They were trained on public research datasets with stricter terms of their own: see "
            "docs/vision-licences.md. Faces are only ever found and counted, never recognised.)")
        if needed:
            say(f"That is {size_text(sum(d.size for d in needed))} to download into {cache_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        for download in downloads:
            _get(download, say)
        _unpack_onnxruntime_here(say)
        say(f"  Putting the models in {vision_folder()}...")
        _make_vision_models(small, say)
    from ..bridges.vision import models_object
    models_object()
    say("The images and vision pillar can find faces, things and text.")
    return 0


# --- the speech and language pillar ----------------------------------------------------------------------------------

SPEECH_PINNED = Path(__file__).parents[1] / "toolchain" / "speech.toml"
TRANSLATORS = ("english-hindi", "hindi-english")
LANGUAGES = {"english-hindi": ("en", "hi"), "hindi-english": ("hi", "en")}


@cache
def speech_pinned() -> dict:
    with open(SPEECH_PINNED, "rb") as f:
        return tomllib.load(f)


def speech_folder() -> Path:
    """Where the speech pillar's parts are kept (ALANKAR_SPEECH chooses another folder):
        whisper/          whisper.dll and ggml's DLLs (the processor's, and Vulkan's if it was built), its headers
                          and import library, and whisper.cpp's LICENSE
        whisper.bin       the Whisper model, with WHISPER-LICENSE.txt
        vad.bin           Silero VAD, which finds where someone is speaking, with VAD-LICENSE.txt
        english-hindi/, hindi-english/
                          each translator: encoder.onnx, decoder.onnx, tokenizer.json, config.json, translator.toml
                          (what kind of model it is, which languages), README.md (its model card) and LICENSE.txt
        NOTICE.txt"""
    if os.environ.get("ALANKAR_SPEECH"):
        return Path(os.environ["ALANKAR_SPEECH"])
    return alankar_home() / "speech"


def vulkan_sdk() -> Path | None:
    """The LunarG Vulkan SDK, if it is installed (only needed to build whisper.cpp for the graphics card)."""
    found = os.environ.get("VULKAN_SDK")
    if found and (Path(found) / "Bin" / "glslc.exe").exists():
        return Path(found)
    root = Path(os.environ.get("SystemDrive", "C:") + "\\") / "VulkanSDK"
    versions = sorted((p for p in root.glob("*") if (p / "Bin" / "glslc.exe").exists()), reverse=True) \
        if root.is_dir() else []
    return versions[0] if versions else None


def whisper_source_download() -> Download:
    w = speech_pinned()["whisper_cpp"]
    return Download(f"speech-{w['file']}", w["url"], w["size"], w["sha256"], what="whisper.cpp's source")


def speech_downloads(small: bool = False) -> list[Download]:
    """whisper.cpp's source, the Whisper model and its licence, and each translator's files, its model card and
    the Apache License 2.0's text (the vision pillar's copy: the same file)."""
    pinned = speech_pinned()
    w = pinned["whisper"]
    prefix = "small_" if small else ""
    found = ([] if whisper_prebuilt() else [whisper_source_download()]) + [
             Download(f"speech-{w[prefix + 'file']}",
                      f"https://huggingface.co/{w['repository']}/resolve/{w['commit']}/{w[prefix + 'file']}",
                      w[prefix + "size"], w[prefix + "sha256"], what="Whisper"),
             Download("speech-whisper-LICENSE", w["licence_url"], w["licence_size"], w["licence_sha256"],
                      what="Whisper's licence")]
    vad = pinned["vad"]
    found += [Download(f"speech-{vad['file']}",
                       f"https://huggingface.co/{vad['repository']}/resolve/{vad['commit']}/{vad['file']}",
                       vad["size"], vad["sha256"], what="Silero VAD"),
              Download("speech-silero-LICENSE", vad["licence_url"], vad["licence_size"], vad["licence_sha256"],
                       what="Silero VAD's licence")]
    for name in TRANSLATORS:
        t = pinned[name]
        base = f"https://huggingface.co/{t['repository']}/resolve/{t['commit']}"
        for file, size, sha in t[prefix + "files"]:
            found.append(Download(f"speech-{name}-{t['commit'][:12]}-{file.replace('/', '-')}", f"{base}/{file}",
                                  size, sha, what=f"Opus-MT {name}"))
        card, size, sha = t["card"]
        found.append(Download(f"speech-{name}-card-{t['original_commit'][:12]}",
                              f"https://huggingface.co/{t['original']}/resolve/{t['original_commit']}/{card}", size,
                              sha, what=f"Opus-MT {name}: its model card"))
    reading = vision_pinned()["reading"]
    base = f"https://huggingface.co/{reading['repository']}/resolve/{reading['commit']}"
    found.append(Download(f"vision-reading-LICENSE-{reading['commit'][:12]}", f"{base}/LICENSE",
                          reading["licence_size"], reading["licence_sha256"], what="the Apache License 2.0"))
    return found


def _speech_fingerprint(small: bool) -> str:
    pinned = speech_pinned()
    prefix = "small_" if small else ""
    return " ".join([pinned["whisper_cpp"]["sha256"], pinned["whisper"][prefix + "sha256"], pinned["vad"]["sha256"],
                     *(pinned[name][prefix + "files"][0][2] for name in TRANSLATORS)])


def speech_installed() -> bool:
    if os.environ.get("ALANKAR_SPEECH"):
        from ..platforms import on_linux
        if on_linux():  # (whisper.cpp built for Linux: _build_whisper_for_linux)
            return (speech_folder() / "whisper" / "libwhisper.so.1").exists()
        return (speech_folder() / "whisper" / "whisper.dll").exists()
    marker = _marker(speech_folder())
    return marker.exists() and marker.read_text().split("\n")[0].strip() in (_speech_fingerprint(False),
                                                                             _speech_fingerprint(True))


def speech_is_small() -> bool:
    marker = _marker(speech_folder())
    return marker.exists() and marker.read_text().split("\n")[0].strip() == _speech_fingerprint(True)


def speech_has_vulkan() -> bool:
    """Was whisper.cpp built for the graphics card too (with Vulkan)?"""
    return (speech_folder() / "whisper" / "ggml-vulkan.dll").exists()


SPEECH_NOTICE = """The speech recogniser and translators this program uses

whisper/       whisper.cpp {whisper_version} (github.com/ggml-org/whisper.cpp), built for this program{vulkan}: MIT
               licence, Copyright (c) 2023-2026 The ggml authors (whisper/LICENSE).
whisper.bin    OpenAI's Whisper {whisper_model}, for whisper.cpp ({whisper_file}): MIT licence, Copyright (c) 2022
               OpenAI (WHISPER-LICENSE.txt). It hears English, Hindi and 97 other languages.{weak}
vad.bin        Silero VAD v6.2.0 (github.com/snakers4/silero-vad), as whisper.cpp's ggml file (ggml-silero-v6.2.0.bin,
               from huggingface.co/ggml-org/whisper-vad): MIT licence, Copyright (c) 2020-present Silero Team
               (VAD-LICENSE.txt). It finds where someone is speaking, so silence and noise aren't heard as words.
english-hindi/, hindi-english/
               Opus-MT, by Helsinki-NLP (the Language Technology Research Group at the University of Helsinki):
               opus-mt-en-hi and opus-mt-hi-en, Apache License 2.0 (LICENSE.txt; README.md is each model's card,
               which gives the licence). These are ONNX files made from those models by Xenova (Joshua Lochner) for
               Transformers.js (huggingface.co/Xenova/opus-mt-en-hi and opus-mt-hi-en){small}; their names here are
               shorter (encoder.onnx, decoder.onnx: encoder_model and decoder_model_merged), and they are otherwise
               unchanged. The training data's own terms are in the OPUS corpus each card names.

The translators are run by ONNX Runtime {ort_version} (onnxruntime.dll), Copyright (c) Microsoft Corporation, MIT
licence (ONNXRUNTIME-LICENSE.txt, with ONNXRUNTIME-ThirdPartyNotices.txt). Reading text aloud uses the voices that
come with Windows.
"""


def _build_whisper(say) -> Path:
    """whisper.cpp built with CMake and Ninja, as a DLL with ggml's backends beside it: the processor's (one for each
    generation of x86 processor; the best is chosen when the program starts) and, if the Vulkan SDK is installed,
    the graphics card's. Gives back the build folder's bin."""
    from ..platforms import on_linux
    if on_linux():
        return _build_whisper_for_linux(say)
    from ..backend.msvc_linker import msvc_environment
    w = speech_pinned()["whisper_cpp"]
    home = speech_folder().parent / "speech-build"
    source, build = home / "s", home / "b"
    for folder in (source, build):
        if folder.exists():
            shutil.rmtree(folder)
    source.mkdir(parents=True)
    say("  Unpacking whisper.cpp's source...")
    top = w["folder"] + "/"
    with zipfile.ZipFile(whisper_source_download().cached) as archive:
        for entry in archive.infolist():
            inside = entry.filename[len(top):] if entry.filename.startswith(top) else ""
            if entry.is_dir() or not inside or inside.split("/")[0] in ("samples", "models", "media"):
                continue
            target = source / inside
            if not target.resolve().is_relative_to(source.resolve()):
                raise InstallError(f"whisper.cpp's archive has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as data, open(target, "wb") as out:
                shutil.copyfileobj(data, out)
    cmake, ninja = build_tools()
    cl, env = msvc_environment()
    vulkan = vulkan_sdk()
    env = {**env, "CC": str(cl), "CXX": str(cl)}
    env["PATH"] = f"{ninja.parent};{Path(cl).parent};" + env["PATH"]  # (Vulkan's shader maker is a CMake project
    #                                                                   of its own, which looks for them there)
    if vulkan:
        env["VULKAN_SDK"] = str(vulkan)
        env["PATH"] = f"{vulkan / 'Bin'};" + env["PATH"]
    log = home / "build.log"
    with open(log, "w", encoding="utf-8") as out:
        say("  Setting up the build (CMake)" + (f", for the processor and, with Vulkan ({vulkan.name}), the graphics "
                                                f"card..." if vulkan else ", for the processor..."))
        done = subprocess.run([str(cmake), "-G", "Ninja", "-S", str(source), "-B", str(build),
                               f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_C_COMPILER={cl}",
                               f"-DCMAKE_CXX_COMPILER={cl}", f"-DGGML_VULKAN={'ON' if vulkan else 'OFF'}", *w["cmake"]],
                              stdout=out, stderr=subprocess.STDOUT, env=env, cwd=home)
        if done.returncode != 0:
            raise InstallError(f"CMake couldn't set up whisper.cpp's build; what it said is in {log}.")
        say(f"  Building whisper.cpp with Microsoft's compiler, on {os.cpu_count()} processors (about a minute with "
            f"many processors)...")
        done = subprocess.run([str(ninja), "-C", str(build), "whisper"], stdout=out, stderr=subprocess.STDOUT,
                              env=env, cwd=home)
        if done.returncode != 0:
            raise InstallError(f"whisper.cpp didn't build; what the compiler said is in {log}.")
    return build


def _make_speech(small: bool, say) -> None:
    pinned = speech_pinned()
    folder = speech_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    from ..platforms import on_linux
    shipped = whisper_prebuilt()
    build = None if shipped else _build_whisper(say)
    say(f"  Putting whisper.cpp, Whisper and the translators in {folder}...")
    if shipped:   # (a Windows release's: built when the release was made)
        shutil.copytree(shipped, work / "whisper")
    elif on_linux():
        (work / "whisper" / "include").mkdir(parents=True)
        _keep_whisper_for_linux(build, work / "whisper")
        _keep_whisper_headers(build, work / "whisper")
    else:
        _keep_whisper_for_windows(build, work / "whisper")
    got = {d.name: d for d in speech_downloads(small)}
    prefix = "small_" if small else ""
    w = pinned["whisper"]
    shutil.copyfile(got[f"speech-{w[prefix + 'file']}"].cached, work / "whisper.bin")
    shutil.copyfile(got["speech-whisper-LICENSE"].cached, work / "WHISPER-LICENSE.txt")
    shutil.copyfile(got[f"speech-{pinned['vad']['file']}"].cached, work / "vad.bin")
    shutil.copyfile(got["speech-silero-LICENSE"].cached, work / "VAD-LICENSE.txt")
    apache = got[f"vision-reading-LICENSE-{vision_pinned()['reading']['commit'][:12]}"].cached
    for name in TRANSLATORS:
        t = pinned[name]
        there = work / name
        there.mkdir()
        short = {"onnx/encoder_model": "encoder.onnx", "onnx/decoder_model_merged": "decoder.onnx"}
        for file, _, _ in t[prefix + "files"]:
            plain = file.removesuffix(".onnx").removesuffix("_quantized")
            shutil.copyfile(got[f"speech-{name}-{t['commit'][:12]}-{file.replace('/', '-')}"].cached,
                            there / short.get(plain, file))
        shutil.copyfile(got[f"speech-{name}-card-{t['original_commit'][:12]}"].cached, there / "README.md")
        shutil.copyfile(apache, there / "LICENSE.txt")
        source_language, target_language = LANGUAGES[name]
        config = json.loads((there / "config.json").read_text(encoding="utf-8"))
        (there / "translator.toml").write_text(
            "# What kind of model this is, and what it translates: the bridge reads only this file (and the files it "
            "names), so\n# another model, such as IndicTrans2, can take this one's place without any program "
            "changing.\n"
            f'kind = "marian"\nfrom = "{source_language}"\ninto = "{target_language}"\nmodel = "{t["original"]}"\n'
            f"beams = 4\nstart = {config['decoder_start_token_id']}\npad = {config['pad_token_id']}\n"
            f"end = {config['eos_token_id']}\nunknown = 1\nlayers = {config['decoder_layers']}\n"
            f"heads = {config['decoder_attention_heads']}\n"
            f"head_size = {config['d_model'] // config['decoder_attention_heads']}\n"
            f"vocabulary = {config['vocab_size']}\n", encoding="utf-8")
    (work / "NOTICE.txt").write_text(SPEECH_NOTICE.format(
        whisper_version=pinned["whisper_cpp"]["version"], whisper_file=w[prefix + "file"],
        whisper_model="small" if small else "large-v3-turbo (quantised to 5 bits)",
        vulkan=" (for the processor, and for graphics cards through Vulkan)" if (work / "whisper" /
                                                                                  "ggml-vulkan.dll").exists() else
        " (for the processor)",
        weak=" (The small model is quicker, but hears Hindi less well.)" if small else "",
        small=", quantised to 8 bits" if small else "",
        ort_version=signals_pinned()["onnxruntime"]["version"]), encoding="utf-8")
    if on_linux():
        notice = work / "NOTICE.txt"
        notice.write_text(notice.read_text(encoding="utf-8").replace("(onnxruntime.dll)", "(libonnxruntime.so.1)")
                          .replace("Reading text aloud uses the voices that\ncome with Windows.",
                                   "Reading text aloud uses eSpeak NG, or the\ndesktop's speech service "
                                   "(speech-dispatcher)."), encoding="utf-8")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    if build is not None:
        shutil.rmtree(build.parent, ignore_errors=True)
    _marker(folder).write_text(_speech_fingerprint(small) + "\n" + ("vulkan" if speech_has_vulkan() else "processor"))


BUILD_TOOLS_PINNED = Path(__file__).parents[1] / "toolchain" / "build_tools.toml"


@cache
def build_tools_pinned() -> dict:
    with open(BUILD_TOOLS_PINNED, "rb") as f:
        return tomllib.load(f)


def build_tools_folder() -> Path:
    """Where Alankar's own CMake and Ninja for Linux are unpacked (toolchain/build_tools.toml)."""
    pins = build_tools_pinned()
    return alankar_home() / "build-tools" / f"cmake-{pins['cmake']['version']}-ninja-{pins['ninja']['version']}"


def _found_build_tool(name: str) -> Path | None:
    """CMake or Ninja: beside Alankar's Python (from its source, requirements-linux-build.lock), on the PATH, or
    Alankar's own copy."""
    beside = Path(sys.executable).parent / name
    if beside.exists():
        return beside
    if found := shutil.which(name):
        return Path(found)
    own = build_tools_folder() / name / build_tools_pinned()[name]["program"]
    return own if own.exists() else None


def build_tools_downloads() -> list[Download]:
    """The pinned CMake and Ninja that would have to be downloaded: none where both are here already."""
    pins = build_tools_pinned()
    return [Download(pins[name]["file"], pins[name]["url"], pins[name]["size"], pins[name]["sha256"],
                     what=pins[name]["what"]) for name in ("cmake", "ninja") if _found_build_tool(name) is None]


def _unpack_build_tool(name: str, download: Download) -> None:
    """The programs (and CMake's modules) from a pinned wheel, which is a zip file: only what is under its data
    folder, with the programs made runnable."""
    pin = build_tools_pinned()[name]
    final = build_tools_folder() / name
    work = final.with_name(f"{name}.unpacking")
    if work.exists():
        shutil.rmtree(work)
    with zipfile.ZipFile(download.cached) as z:
        for entry in z.infolist():
            if entry.is_dir() or not entry.filename.startswith(pin["inside"]):
                continue
            target = work / entry.filename[len(pin["inside"]):]
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"{download.name} has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as data, open(target, "wb") as out:
                shutil.copyfileobj(data, out)
            if (entry.external_attr >> 16) & 0o111 or entry.filename.endswith(pin["program"]):
                target.chmod(0o755)
    if not (work / pin["program"]).exists():
        raise InstallError(f"{download.name} has no {pin['program']} under {pin['inside']}.")
    if final.exists():
        shutil.rmtree(final)
    os.replace(work, final)


def linux_build_tools(say=print) -> tuple[Path, Path]:
    """CMake and Ninja on Linux, which OpenCASCADE's and whisper.cpp's builds need: the ones already here, or
    Alankar's own, downloaded (toolchain/build_tools.toml: size and SHA-256 checked) and unpacked once. The
    install that calls this has already said their size and asked."""
    for download in build_tools_downloads():
        name = "cmake" if download.name.startswith("cmake") else "ninja"
        _get(download, say)
        say(f"  Unpacking {name} into {build_tools_folder() / name}...")
        _unpack_build_tool(name, download)
    cmake, ninja = _found_build_tool("cmake"), _found_build_tool("ninja")
    if cmake is None or ninja is None:
        raise InstallError("CMake and Ninja were unpacked, but aren't where they should be: "
                           f"{build_tools_folder()}. Please report this.")
    return cmake, ninja


def build_tools_said(say=print) -> None:
    """The line an install says, before it asks, about CMake and Ninja when they must be downloaded."""
    needed = build_tools_downloads()
    if needed:
        pins = build_tools_pinned()
        names = [pins[d.name.split("-")[0]] for d in needed]
        say(f"  To build it: {' and '.join(p['what'].split(',')[0] + ' (' + p['licence'] + ')' for p in names)}, "
            f"{size_text(sum(d.size for d in needed))}, kept in {build_tools_folder()}")


def _zig_tools(folder: Path) -> dict[str, Path]:
    """Little scripts CMake can take as its C and C++ compilers and its archiver: Zig's (the same Zig that builds
    the programs), for x86-64 Linux at this computer's glibc."""
    import shlex
    from ..bridges.linux import for_glibc, zig, zig_target
    with for_glibc():
        target = zig_target()
    command = " ".join(shlex.quote(part) for part in zig())
    folder.mkdir(parents=True, exist_ok=True)
    made = {}
    for name, tool in (("cc", f"cc -target {target}"), ("c++", f"c++ -target {target}"), ("ar", "ar"),
                       ("ranlib", "ranlib")):
        script = folder / f"zig-{name}"
        script.write_text(f'#!/bin/sh\nexec {command} {tool} "$@"\n', encoding="utf-8")
        script.chmod(0o755)
        made[name] = script
    return made


def _build_whisper_for_linux(say) -> Path:
    """whisper.cpp built for Linux with CMake, Ninja and Zig, for this computer's glibc and the processor only:
    libwhisper.so.1, libggml.so.1 and libggml-base.so.1 (each finds the others beside itself: $ORIGIN), and ggml's
    processor backends, one for each generation of x86 processor (the best is chosen when the program starts).
    Gives back the build folder."""
    w = speech_pinned()["whisper_cpp"]
    home = speech_folder().parent / "speech-build"
    source, build = home / "s", home / "b"
    for folder in (source, build, home / "zig"):
        if folder.exists():
            shutil.rmtree(folder)
    source.mkdir(parents=True)
    say("  Unpacking whisper.cpp's source...")
    top = w["folder"] + "/"
    with zipfile.ZipFile(whisper_source_download().cached) as archive:
        for entry in archive.infolist():
            inside = entry.filename[len(top):] if entry.filename.startswith(top) else ""
            if entry.is_dir() or not inside or inside.split("/")[0] in ("samples", "models", "media"):
                continue
            target = source / inside
            if not target.resolve().is_relative_to(source.resolve()):
                raise InstallError(f"whisper.cpp's archive has an unsafe name in it: {entry.filename}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as data, open(target, "wb") as out:
                shutil.copyfileobj(data, out)
    cmake, ninja = linux_build_tools(say)
    tools = _zig_tools(home / "zig")
    log = home / "build.log"
    with open(log, "w", encoding="utf-8") as out:
        say("  Setting up the build (CMake), for the processor...")
        done = subprocess.run([str(cmake), "-G", "Ninja", "-S", str(source), "-B", str(build),
                               f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_C_COMPILER={tools['cc']}",
                               f"-DCMAKE_CXX_COMPILER={tools['c++']}", f"-DCMAKE_AR={tools['ar']}",
                               f"-DCMAKE_RANLIB={tools['ranlib']}", "-DGGML_VULKAN=OFF", *w["cmake"],
                               "-DCMAKE_BUILD_WITH_INSTALL_RPATH=ON", "-DCMAKE_INSTALL_RPATH=$ORIGIN",
                               "-DCMAKE_SHARED_LINKER_FLAGS=-s",
                               "-DCMAKE_MODULE_LINKER_FLAGS=-s"],
                              stdout=out, stderr=subprocess.STDOUT, cwd=home, stdin=subprocess.DEVNULL)
        if done.returncode != 0:
            raise InstallError(f"CMake couldn't set up whisper.cpp's build; what it said is in {log}.")
        say(f"  Building whisper.cpp with Zig, on {os.cpu_count()} processors (about a minute with many "
            f"processors)...")
        done = subprocess.run([str(ninja), "-C", str(build), "whisper"], stdout=out, stderr=subprocess.STDOUT,
                              cwd=home, stdin=subprocess.DEVNULL)
        if done.returncode != 0:
            raise InstallError(f"whisper.cpp didn't build; what the compiler said is in {log}.")
    return build


def _keep_whisper_headers(build: Path, there: Path) -> None:
    """whisper.cpp's headers (include/: whisper.h and ggml's, which the bridge is built against) and its LICENSE."""
    source = build.parent / "s"
    for header in [source / "include" / "whisper.h", *(source / "ggml" / "include").glob("*.h")]:
        shutil.copyfile(header, there / "include" / header.name)
    shutil.copyfile(source / "LICENSE", there / "LICENSE")


def _keep_whisper_for_windows(build: Path, there: Path) -> None:
    """whisper.dll and ggml's DLLs (the processor's backends, and Vulkan's if it was built), the import libraries a
    program links with (lib/), the headers and the LICENSE."""
    (there / "lib").mkdir(parents=True)
    (there / "include").mkdir()
    for dll in (build / "bin").glob("*.dll"):
        shutil.copyfile(dll, there / dll.name)
    for lib in ("whisper.lib", "ggml.lib", "ggml-base.lib"):
        found = next(build.rglob(lib), None)
        if found is None:
            raise InstallError(f"whisper.cpp built, but {lib} isn't there.")
        shutil.copyfile(found, there / "lib" / lib)
    _keep_whisper_headers(build, there)


def whisper_prebuilt_name() -> str:
    """The name a Windows release gives whisper.cpp, built (in alankar/bridges/prebuilt): what it is built from."""
    w = speech_pinned()["whisper_cpp"]
    made = hashlib.sha256("\0".join([w["sha256"], *w["cmake"], "GGML_VULKAN=ON"]).encode()).hexdigest()[:16]
    return f"whisper-{w['version']}-vulkan-{made}"


def whisper_prebuilt() -> Path | None:
    """A Windows release's whisper.cpp, built when the release was made, for the processor and, through Vulkan, for
    graphics cards: so a person's computer needs neither the Build Tools nor the Vulkan SDK (a program uses the
    vulkan-1.dll that comes with the graphics driver)."""
    from ..platforms import on_linux
    if on_linux():
        return None
    from ..bridges.build import PREBUILT
    folder = PREBUILT / whisper_prebuilt_name()
    return folder if (folder / "whisper.dll").exists() else None


def prebuild_whisper(target: Path, say=print) -> Path:
    """For a Windows release: whisper.cpp built from its pinned source, with Vulkan, into target/<its name>. The
    computer making the release needs the Build Tools and the LunarG Vulkan SDK."""
    if vulkan_sdk() is None:
        raise InstallError("Making a Windows release needs the LunarG Vulkan SDK, to build whisper.cpp for graphics "
                           "cards too ([vulkan_sdk] in alankar/toolchain/speech.toml).")
    _get(whisper_source_download(), say)
    build = _build_whisper(say)
    there = target / whisper_prebuilt_name()
    if there.exists():
        shutil.rmtree(there)
    _keep_whisper_for_windows(build, there)
    if not (there / "ggml-vulkan.dll").exists():
        raise InstallError("whisper.cpp built, but without Vulkan (ggml-vulkan.dll isn't there).")
    shutil.rmtree(build.parent, ignore_errors=True)
    return there


def _keep_whisper_for_linux(build: Path, there: Path) -> None:
    """whisper.cpp's shared libraries for Linux, each under its own name (its SONAME), and ggml's processor
    backends."""
    found = build / "bin"
    for name in ("libwhisper.so.1", "libggml.so.1", "libggml-base.so.1"):
        if not (found / name).exists():
            raise InstallError(f"whisper.cpp built, but {name} isn't there.")
        shutil.copyfile((found / name).resolve(), there / name)
    backends = sorted(found.glob("libggml-cpu-*.so"))
    if not backends:
        raise InstallError("whisper.cpp built, but ggml's processor backends (libggml-cpu-*.so) aren't there.")
    for backend in backends:
        shutil.copyfile(backend, there / backend.name)
    for library in there.glob("lib*.so*"):
        library.chmod(0o755)


def install_speech_for_linux(yes: bool = False, say=print, ask=input, small: bool = False) -> int:
    """'alankar install speech' on Linux: whisper.cpp built here with Zig (for the processor), Whisper, Silero VAD,
    Opus-MT and ONNX Runtime for Linux, from the same pinned files as on Windows (each already in the cache is used
    when its size and SHA-256 match). Reading aloud needs none of it: eSpeak NG and speech-dispatcher come with Linux."""
    ort = signals_pinned()["onnxruntime"]
    pinned = speech_pinned()
    if speech_installed() and speech_is_small() == small and onnxruntime_linux_installed():
        say(f"The speech pillar is already installed{' (the smaller models)' if small else ''}, for the processor.")
    else:
        downloads = ([] if onnxruntime_linux_installed() else [onnxruntime_download()]) + speech_downloads(small)
        needed = [d for d in downloads + build_tools_downloads()
                  if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
        w = pinned["whisper"]
        prefix = "small_" if small else ""
        say("Reading text aloud needs nothing more: it uses eSpeak NG (sudo apt install espeak-ng, if it isn't there "
            "yet) and the desktop's speech service. Hearing speech and translating need:")
        say(f"  whisper.cpp {pinned['whisper_cpp']['version']}'s source (MIT licence), "
            f"{size_text(pinned['whisper_cpp']['size'])}, built here with Zig, for the processor")
        build_tools_said(say)
        say(f"  OpenAI's Whisper {'small' if small else 'large-v3-turbo (5-bit)'} (MIT licence), "
            f"{size_text(w[prefix + 'size'])}: it hears English and Hindi"
            + (". Its Hindi is noticeably weaker than the full model's." if small else "."))
        say(f"  Silero VAD v6.2.0 (MIT licence), {size_text(pinned['vad']['size'])}: it finds where someone is "
            f"speaking, so silence and noise aren't heard as words")
        for name in TRANSLATORS:
            t = pinned[name]
            size = sum(f[1] for f in t[prefix + "files"])
            say(f"  Opus-MT {name.replace('-', ' to ')} ({t['original']}, Apache License 2.0, as ONNX files "
                f"converted by Xenova){' in 8 bits' if small else ''}: {size_text(size)}")
        if not onnxruntime_linux_installed():
            say(f"  and ONNX Runtime {ort['version']} (MIT licence, Microsoft), which runs the translators: its "
                f"{_onnxruntime_kept()} kept.")
        if needed:
            say(f"That is {size_text(sum(d.size for d in needed))} to download into {cache_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        for download in downloads:
            _get(download, say)
        install_onnxruntime_for_linux(say)
        _make_speech(small, say)
    from ..bridges.speech import bridge_object
    bridge_object()
    say("The speech and language pillar can hear, translate and speak, on the processor.")
    return 0


def install_speech(yes: bool = False, say=print, ask=input, small: bool = False) -> int:
    from ..platforms import on_linux
    if on_linux():
        return install_speech_for_linux(yes, say, ask, small)
    ort = signals_pinned()["onnxruntime"]
    pinned = speech_pinned()
    vulkan = vulkan_sdk()
    built_for_gpu = speech_has_vulkan()
    if speech_installed() and speech_is_small() == small and (built_for_gpu or not vulkan):
        say(f"The speech pillar is already installed{' (the smaller models)' if small else ''}"
            f"{', for the graphics card too' if built_for_gpu else ', for the processor'}.")
    else:
        downloads = ([] if onnxruntime_installed() else [onnxruntime_download()]) + speech_downloads(small)
        needed = [d for d in downloads if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
        w = pinned["whisper"]
        prefix = "small_" if small else ""
        say("Reading text aloud needs nothing more: it uses the voices that come with Windows. Hearing speech and "
            "translating need:")
        shipped = whisper_prebuilt()
        if shipped:
            say(f"  whisper.cpp {pinned['whisper_cpp']['version']} (MIT licence) came with Alankar, built for the "
                f"processor and for graphics cards (Vulkan): nothing to download or build for it")
        else:
            say(f"  whisper.cpp {pinned['whisper_cpp']['version']}'s source (MIT licence), "
                f"{size_text(pinned['whisper_cpp']['size'])}, built here with Microsoft's compiler")
        say(f"  OpenAI's Whisper {'small' if small else 'large-v3-turbo (5-bit)'} (MIT licence), "
            f"{size_text(w[prefix + 'size'])}: it hears English and Hindi"
            + (". Its Hindi is noticeably weaker than the full model's." if small else "."))
        say(f"  Silero VAD v6.2.0 (MIT licence), {size_text(pinned['vad']['size'])}: it finds where someone is "
            f"speaking, so silence and noise aren't heard as words")
        for name in TRANSLATORS:
            t = pinned[name]
            size = sum(f[1] for f in t[prefix + "files"])
            say(f"  Opus-MT {name.replace('-', ' to ')} ({t['original']}, Apache License 2.0, as ONNX files "
                f"converted by Xenova){' in 8 bits' if small else ''}: {size_text(size)}")
        if not onnxruntime_installed():
            say(f"  and ONNX Runtime {ort['version']} (MIT licence, Microsoft), which runs the translators: about "
                f"22 MB kept.")
        if vulkan and not shipped:
            say(f"  The Vulkan SDK ({vulkan.name}) is installed, so whisper.cpp is built for the graphics card too.")
        elif not shipped:
            say("  The Vulkan SDK isn't installed, so whisper.cpp is built for the processor only (it works, more "
                "slowly). To use the graphics card, install the LunarG Vulkan SDK (vulkan.lunarg.com; it needs an "
                "administrator) and run 'alankar install speech' again.")
        if needed:
            say(f"That is {size_text(sum(d.size for d in needed))} to download into {cache_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        for download in downloads:
            _get(download, say)
        if not onnxruntime_installed():
            say(f"  Unpacking ONNX Runtime into {onnxruntime_folder()}...")
            _unpack_onnxruntime(onnxruntime_download(), say)
        _make_speech(small, say)
    from ..bridges.speech import bridge_object
    bridge_object()
    say("The speech and language pillar can hear, translate and speak"
        + (", using the graphics card when there is one." if speech_has_vulkan() else ", on the processor."))
    return 0


# --- the documents and print pillar: PDFium, for reading and printing PDFs -----------------------------------------

DOCUMENTS_PINNED = Path(__file__).parents[1] / "toolchain" / "documents.toml"


@cache
def documents_pinned() -> dict:
    with open(DOCUMENTS_PINNED, "rb") as f:
        return tomllib.load(f)


def _pdfium_pin() -> dict:
    """PDFium for this system: [pdfium] for Windows, [pdfium_linux] for Linux."""
    from ..platforms import on_linux
    return documents_pinned()["pdfium_linux" if on_linux() else "pdfium"]


def pdfium_download() -> Download:
    pdfium = _pdfium_pin()
    return Download(pdfium["file"], pdfium["url"], pdfium["size"], pdfium["sha256"], what=pdfium["what"])


def pdfium_folder() -> Path:
    """Where PDFium is unpacked: bin/pdfium.dll, lib/pdfium.dll.lib, include/, licenses/ (on Linux,
    lib/libpdfium.so, in a folder of its own; ALANKAR_PDFIUM chooses another)."""
    from ..platforms import on_linux
    if os.environ.get("ALANKAR_PDFIUM"):
        return Path(os.environ["ALANKAR_PDFIUM"])
    return alankar_home() / "pdfium" / (_pdfium_pin()["version"].replace("/", "-") + ("-linux" if on_linux() else ""))


def pdfium_installed() -> bool:
    if os.environ.get("ALANKAR_PDFIUM"):
        return (pdfium_folder() / "include" / "fpdfview.h").exists()
    marker = _marker(pdfium_folder())
    return marker.exists() and marker.read_text().strip() == _pdfium_pin()["sha256"]


PDFIUM_NOTICE = """PDFium, as used by this program to read and print PDFs
======================================================

{library} is PDFium {version} (pdfium.googlesource.com), Google's PDF engine, built for {system} by a third
party: pdfium-binaries (github.com/bblanchon/pdfium-binaries), release {release}. It is not Google's own build.

PDFium: Copyright 2014 The PDFium Authors, under the BSD 3-clause licence and the Apache License 2.0 (pdfium.txt).
pdfium-binaries' build scripts: Copyright 2014-2025 Benoit Blanchon, MIT licence (pdfium-binaries-LICENSE.txt).

Built into {library}, each under the licence in this folder:
  FreeType {freetype} (freetype.txt)          libjpeg-turbo (libjpeg_turbo.md, libjpeg_turbo.ijg)
  libpng (libpng.txt)                         zlib (zlib.txt)
  OpenJPEG (libopenjpeg.txt)                  Little CMS (lcms.txt)
  Anti-Grain Geometry 2.3 (agg23.txt)         Abseil (abseil.txt)
  Highway (highway.txt)                       LLVM's libc (llvm-libc.txt)
  ICU (icu.txt)                               HarfBuzz (harfbuzz.txt)
  simdutf (simdutf.txt)                       fast_float (fast_float.txt)
  dragonbox (dragonbox-Apache2-LLVM.txt, dragonbox-Boost.txt)

{credit}

This software is based in part on the work of the Independent JPEG Group.
"""


def _unpack_pdfium(download: Download, say) -> None:
    """bin/pdfium.dll, lib/pdfium.dll.lib, include/, LICENSE and licenses/ (nothing else), then NOTICE.txt. (On
    Linux, lib/libpdfium.so in place of the first two.)"""
    import tarfile
    from ..platforms import on_linux
    pdfium = _pdfium_pin()
    folder = pdfium_folder()
    work = folder.with_name(folder.name + ".unpacking")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    wanted = ("bin/pdfium.dll", "lib/pdfium.dll.lib", "LICENSE", "VERSION")
    if on_linux():
        wanted = ("lib/libpdfium.so", "LICENSE", "VERSION")
    with tarfile.open(download.cached, "r:gz") as archive:
        for entry in archive.getmembers():
            name = entry.name.removeprefix("./")
            if not entry.isfile():
                continue
            if not (name in wanted or (name.startswith("include/") and name.endswith(".h"))
                    or name.startswith("licenses/")):
                continue
            target = work / name
            if not target.resolve().is_relative_to(work.resolve()):  # (a name that would climb out of the folder)
                raise InstallError(f"The PDFium archive has an unsafe name in it: {entry.name}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(entry) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 22)
    missing = [name for name in (*wanted, "include/fpdfview.h", "include/fpdf_text.h")
               if not (work / name).exists()]
    missing += [f"licenses/{name}" for name in pdfium["licences"] if not (work / "licenses" / name).exists()]
    if missing:
        raise InstallError(f"The PDFium archive is missing {', '.join(missing)}.")
    (work / "NOTICE.txt").write_text(PDFIUM_NOTICE.format(version=pdfium["pdfium_version"], release=pdfium["version"],
                                                          freetype=pdfium["freetype_version"],
                                                          credit=pdfium["freetype_credit"],
                                                          library="libpdfium.so" if on_linux() else "pdfium.dll",
                                                          system="64-bit Linux (x86-64, glibc)" if on_linux()
                                                          else "64-bit Windows"), encoding="utf-8")
    if on_linux():
        (work / "lib" / "libpdfium.so").chmod(0o755)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(pdfium["sha256"])


def install_documents(yes: bool = False, say=print, ask=input) -> int:
    download = pdfium_download()
    version = _pdfium_pin()["version"]
    if pdfium_installed():
        say(f"PDFium ({version}) is already installed.")
    else:
        needed = not (download.cached.exists() and download.cached.stat().st_size == download.size)
        say(f"Reading and printing PDFs needs PDFium, Google's PDF engine, as built by pdfium-binaries ({version}; "
            f"BSD 3-clause and Apache 2.0, with permissive licences for what is built into it, all listed in "
            f"docs/documents-licences.md): {download.name} "
            f"({'already downloaded' if not needed else size_text(download.size)}). Making PDFs needs nothing.")
        if needed:
            say(f"That is {size_text(download.size)} to download into {cache_folder()}; it is unpacked into "
                f"{pdfium_folder()}.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        _get(download, say)
        say(f"  Unpacking PDFium into {pdfium_folder()}...")
        _unpack_pdfium(download, say)
    from ..platforms import on_linux
    if on_linux():  # (built for glibc, as a program that reads PDFs is)
        from ..bridges.documents import linux_read_object
        from ..bridges.linux import for_glibc
        with for_glibc():
            linux_read_object()
    else:
        from ..bridges.documents import bridge_object
        bridge_object()
    say("The documents and print pillar can read and print PDFs too.")
    return 0


# --- the maps and location pillar: Natural Earth -----------------------------------------------------------------

MAPS_PINNED = Path(__file__).parents[1] / "toolchain" / "maps.toml"

MAPS_LICENCE = """The map data in this folder was made by Alankar from Natural Earth (naturalearthdata.com).

Natural Earth is in the public domain: "All versions of Natural Earth raster + vector map data found on this website
are in the public domain. You may use the maps in any manner, including modifying the content and design,
electronic dissemination, and offset printing." (naturalearthdata.com/about/terms-of-use)

Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com.

Files used (each checked against its pinned size and SHA-256, alankar/toolchain/maps.toml):
{files}

The roads are Natural Earth's major roads (1:10 million scale), not streets: routes found on them are approximate.
"""


@cache
def maps_pinned() -> dict:
    with open(MAPS_PINNED, "rb") as f:
        return tomllib.load(f)


def maps_downloads() -> list[Download]:
    return [Download(f["name"], f["url"], f["size"], f["sha256"], what=f["what"]) for f in maps_pinned()["files"]]


def maps_folder() -> Path:
    """Where the map data is made (ALANKAR_MAPS chooses another)."""
    if os.environ.get("ALANKAR_MAPS"):
        return Path(os.environ["ALANKAR_MAPS"])
    return alankar_home() / "maps" / "natural-earth"


def _maps_fingerprint() -> str:
    return hashlib.sha256("".join(f["sha256"] for f in maps_pinned()["files"]).encode()).hexdigest()


def maps_installed() -> bool:
    marker = _marker(maps_folder())
    return marker.exists() and marker.read_text().strip() == _maps_fingerprint()


def _make_map_data(say) -> None:
    from ..bridges.maps.data import from_natural_earth
    pinned = maps_pinned()
    folder = maps_folder()
    work = folder.with_name(folder.name + ".making")
    if work.exists():
        shutil.rmtree(work)
    zips = {f["layer"]: cache_folder() / f["name"] for f in pinned["files"]}
    made = from_natural_earth(zips, work, say)
    (work / "LICENCE.txt").write_text(MAPS_LICENCE.format(files="\n".join(
        f"  {f['name']} (version {f['version']}): {f['what']}; SHA-256 {f['sha256']}" for f in pinned["files"])),
        encoding="utf-8", newline="\n")
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(work, folder)
    _marker(folder).write_text(_maps_fingerprint())
    say(f"  {made['places']:,} towns and cities, {made['roads']:,} roads joined at {made['nodes']:,} points, and "
        f"{made['shapes']:,} outlines of land, lakes and borders.")


def install_maps(yes: bool = False, say=print, ask=input) -> int:
    pinned = maps_pinned()
    downloads = maps_downloads()
    if maps_installed():
        say(f"The map data (made from {pinned['name']}) is already installed in {maps_folder()}.")
    else:
        needed = [d for d in downloads if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
        total = sum(d.size for d in needed)
        say(f"Finding places by name, routes by road, and drawing land and borders under a map need map data, made "
            f"from {pinned['name']}. Its licence: {pinned['licence']}. The roads are major roads only, so routes are "
            f"approximate.")
        for d in downloads:
            say(f"  {d.name}: {d.what} ({'already downloaded' if d not in needed else size_text(d.size)})")
        if needed:
            say(f"That is {size_text(total)} to download into {cache_folder()}; the map data (about 10 MB) is made "
                f"from it in {maps_folder()}. Nothing is sent anywhere but the requests for these files.")
            if not yes:
                try:
                    answer = ask("Download it? (yes or no) ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    say("Nothing was downloaded.")
                    return 1
        for d in downloads:
            _get(d, say)
        say(f"  Making the map data in {maps_folder()}...")
        _make_map_data(say)
    from ..platforms import on_linux
    if not on_linux():  # (on Linux, the bridge is built with the system's cairo when a program first uses it)
        from ..bridges.maps import bridge_object
        bridge_object()
    say("The maps and location pillar is ready.")
    return 0


def main(what: str | None, yes: bool = False, sample: bool = False, small: bool = False) -> int:
    if sample and what is None:
        what = "sample"
    if what is None:
        print("Say what to install: 'alankar install games', for example, or 'alankar install --sample' for the "
              "healthcare pillar's sample scan.", file=sys.stderr)
        return 1
    if sample and what != "sample":
        code = main(what, yes)
        return code or main("sample", yes)
    installers = {"ai": install_ai, "ai-for-processor": lambda yes: install_ai(yes, processor=True),
                  "games": install_games, "media": install_media, "design": install_design,
                  "security": install_security, "security-for-linux": install_security_for_linux,
                  "records": install_records, "internet": install_internet,
                  "internet-for-linux": install_internet_for_linux,
                  "signals": install_signals, "sample": install_sample,
                  "vision": lambda yes: install_vision(yes, small=small),
                  "speech": lambda yes: install_speech(yes, small=small), "documents": install_documents,
                  "maps": install_maps}
    if what not in installers:
        print(f"I don't know how to install '{what}'. Write 'alankar install ai', 'alankar install games', "
              f"'alankar install media', 'alankar install design', 'alankar install security', 'alankar "
              f"install signals', 'alankar install vision', 'alankar install speech', 'alankar install documents' or "
              f"'alankar install maps'.", file=sys.stderr)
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

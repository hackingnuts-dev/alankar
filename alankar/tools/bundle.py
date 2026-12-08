"""The offline bundle: every pillar's pinned files, for a computer with no internet.

    alankar bundle E:\\alankar-offline          on a computer with internet: every pillar's files for this kind of
                                                computer (Windows x64, or Linux x64), downloaded or taken from the
                                                cache, each checked against its pinned size and SHA-256, into the
                                                folder (or a USB drive), with bundle.toml listing them
    alankar install --from E:\\alankar-offline  on the offline computer: each file checked again, put in Alankar's
                                                cache, then every pillar (or the one named) installed from it, as
                                                'alankar install' does, with downloading switched off

Nothing is re-hosted: the bundle is made by the person, from the same pinned sources 'alankar install' uses, and
each file keeps the licence given with its pin (alankar/toolchain/*.toml). Alankar itself (the installer or the
.tar.xz) is copied beside it by hand.
"""

from __future__ import annotations

import os
import shutil
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from . import install
from .install import Download, InstallError, size_text

MANIFEST = "bundle.toml"
FILES = "files"
OFFLINE = "ALANKAR_OFFLINE"   # (set while installing from a bundle: nothing may be downloaded)

# Every pillar 'alankar install' knows, in the order a bundle installs them (each one's files are listed by
# pillar_downloads).
PILLARS = ("games", "media", "design", "security", "records", "internet", "signals", "vision", "speech",
           "documents", "maps", "ai", "sample")


def _system() -> str:
    from ..platforms import on_linux
    return "linux-x64" if on_linux() else "windows-x64"


def _build_tools() -> list[Download]:
    """CMake and Ninja, always (the offline computer may not have them): Linux builds OpenCASCADE and whisper.cpp."""
    pins = install.build_tools_pinned()
    return [Download(pins[name]["file"], pins[name]["url"], pins[name]["size"], pins[name]["sha256"],
                     what=pins[name]["what"]) for name in ("cmake", "ninja")]


def _ai() -> list[Download]:
    """LibTorch and the handwritten digits; on Linux both LibTorch builds (the processor's, and the NVIDIA cards'
    with NVIDIA's libraries), since the offline computer's card isn't known here."""
    from ..platforms import on_linux
    if not on_linux():
        return install.downloads()
    found = []
    for choice in ("libtorch_linux", "libtorch_linux_cuda"):
        install._linux_choice = choice
        try:
            found += install.downloads()
        finally:
            install._linux_choice = None
    return found


def pillar_downloads(pillar: str, small: bool = False) -> list[Download]:
    """Every file the pillar's 'alankar install' may download on this kind of computer, whatever is installed here
    already (with small: also the smaller models 'install vision --small' and 'install speech --small' use)."""
    from ..platforms import on_linux
    linux = on_linux()
    if pillar == "games":
        return [install.raylib_download()]
    if pillar == "media":
        return [install.ffmpeg_download()]
    if pillar == "design":
        return [install.occt_download(), *(_build_tools() if linux else [])]
    if pillar == "security":   # (libsodium's source; with ALANKAR_TOOLCHAIN=msvc, its build for Microsoft's too)
        return [install.sodium_source_download(), *([install.sodium_download()] if
                                                     not linux and install._sodium_by_microsoft() else [])]
    if pillar == "records":
        return [install.sqlite_download()]
    if pillar == "internet":
        return [install.mbedtls_download()]
    if pillar == "signals":
        return [install.onnxruntime_download(), *install.sound_model_downloads()]
    if pillar == "vision":
        return [install.onnxruntime_download(), *install.vision_downloads(False),
                *(install.vision_downloads(True) if small else [])]
    if pillar == "speech":
        found = [install.onnxruntime_download(), *install.speech_downloads(False),
                 *(install.speech_downloads(True) if small else []), *(_build_tools() if linux else [])]
        return found
    if pillar == "documents":
        return [install.pdfium_download()]
    if pillar == "maps":
        return install.maps_downloads()
    if pillar == "ai":
        return _ai()
    if pillar == "sample":
        return [install.sample_download()]
    raise InstallError(f"There is no pillar called '{pillar}'. The pillars: {', '.join(PILLARS)}.")


def bundle_downloads(pillars: list[str] | None = None, small: bool = False) -> dict[str, tuple[Download, list[str]]]:
    """Each file, by name, once (a file several pillars use, such as ONNX Runtime, is listed with all of them)."""
    found: dict[str, tuple[Download, list[str]]] = {}
    for pillar in pillars or PILLARS:
        for download in pillar_downloads(pillar, small):
            if download.name in found:
                found[download.name][1].append(pillar)
            else:
                found[download.name] = (download, [pillar])
    return found


def _same_file(download: Download, path: Path) -> bool:
    """Is this exactly the pinned file (its size, then its SHA-256)? Never deletes it (it may be on the bundle)."""
    if not path.is_file() or path.stat().st_size != download.size:
        return False
    return install.fingerprints(path)[0] == download.sha256


def _place(source: Path, target: Path) -> None:
    """A hard link where the disk allows it (no space used), otherwise a copy."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def _toml_text(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def make_bundle(folder: Path, pillars: list[str] | None = None, small: bool = False, yes: bool = False, say=print,
                ask=input) -> int:
    folder = Path(folder).resolve()
    wanted = bundle_downloads(pillars, small)
    there = folder / FILES
    needed = [d for d, _ in wanted.values() if not _same_file(d, there / d.name)]
    to_fetch = [d for d in needed if not (d.cached.exists() and d.cached.stat().st_size == d.size)]
    say(f"An offline bundle for {_system()}, in {folder}:")
    for pillar in pillars or PILLARS:
        files = [d for d, users in wanted.values() if pillar in users]
        say(f"  {pillar}: {len(files)} file{'s' if len(files) != 1 else ''}, {size_text(sum(d.size for d in files))}")
    total = sum(d.size for d, _ in wanted.values())
    say(f"That is {size_text(total)} in all (each file once); {size_text(sum(d.size for d in to_fetch))} of it to "
        f"download into {install.cache_folder()}, the rest already there.")
    say("Each file keeps the licence given with its pin (alankar/toolchain/*.toml), and is checked against its "
        "pinned size and SHA-256.")
    if to_fetch and not yes:
        try:
            answer = ask("Download it? (yes or no) ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            say("Nothing was downloaded.")
            return 1
    for download in needed:
        install._get(download, say)   # (downloaded, or the cache's copy, checked against its pin)
        _place(download.cached, there / download.name)
    lines = ["# An Alankar offline bundle: 'alankar install --from <this folder>' on a computer with no internet.",
             "# Each file is in files/, and is checked against its size and SHA-256 again before it is used.",
             f"alankar = {_toml_text(install_version())}", f"system = {_toml_text(_system())}",
             f"made = {_toml_text(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))}",
             f"pillars = [{', '.join(_toml_text(p) for p in (pillars or PILLARS))}]", ""]
    for download, users in wanted.values():
        lines += ["[[file]]", f"name = {_toml_text(download.name)}", f"size = {download.size}",
                  f"sha256 = {_toml_text(download.sha256)}"]
        if download.md5:
            lines.append(f"md5 = {_toml_text(download.md5)}")
        lines += [f"url = {_toml_text(download.url)}", f"what = {_toml_text(download.what)}",
                  f"pillars = [{', '.join(_toml_text(p) for p in users)}]", ""]
    (folder / MANIFEST).write_text("\n".join(lines), encoding="utf-8")
    say(f"Done: {len(wanted)} files, {size_text(total)}, and {MANIFEST}. On the offline computer: "
        f"alankar install --from {folder}")
    return 0


def install_version() -> str:
    from .. import __version__
    return __version__


def read_bundle(folder: Path) -> dict:
    manifest = Path(folder) / MANIFEST
    if not manifest.is_file():
        raise InstallError(f"{folder} isn't an Alankar offline bundle: it has no {MANIFEST}. Make one with 'alankar "
                           f"bundle {folder}' on a computer with internet.")
    with open(manifest, "rb") as f:
        return tomllib.load(f)


def install_from(folder: Path, what: str | None = None, yes: bool = False, say=print) -> int:
    """Check each of the bundle's files the pillar (or every pillar in it) needs, put it in the cache, and install
    with downloading switched off."""
    folder = Path(folder).resolve()
    bundle = read_bundle(folder)
    if bundle.get("system") != _system():
        raise InstallError(f"This bundle is for {bundle.get('system')}, and this computer is {_system()}: make one on "
                           f"a computer of this kind.")
    pillars = [what] if what else list(bundle.get("pillars", []))
    missing = [p for p in pillars if p not in bundle.get("pillars", [])]
    if missing:
        raise InstallError(f"This bundle doesn't have the {missing[0]} pillar (it has: "
                           f"{', '.join(bundle.get('pillars', []))}).")
    files = [f for f in bundle.get("file", []) if set(f["pillars"]) & set(pillars)]
    say(f"Checking {len(files)} files from {folder} ({size_text(sum(f['size'] for f in files))})...")
    for entry in files:
        download = Download(entry["name"], entry.get("url", ""), entry["size"], entry["sha256"], entry.get("md5", ""),
                            entry.get("what", ""))
        source = folder / FILES / entry["name"]
        if _same_file(download, download.cached):
            continue
        if not _same_file(download, source):
            raise InstallError(f"{entry['name']} in the bundle isn't the file it lists (or isn't there): nothing of "
                               f"it was used. Make the bundle again.")
        _place(source, download.cached)
    say("Every file matches its size and SHA-256.")
    before = os.environ.get(OFFLINE)
    os.environ[OFFLINE] = "1"
    try:
        for pillar in pillars:
            say(f"--- {pillar}")
            code = install.main(pillar, yes=yes)
            if code:
                return code
    finally:
        if before is None:
            del os.environ[OFFLINE]
        else:
            os.environ[OFFLINE] = before
    return 0


def main(folder: Path, pillars: list[str] | None, small: bool, yes: bool) -> int:
    try:
        for pillar in pillars or []:
            pillar_downloads(pillar)   # (an unknown name is said before anything is done)
        return make_bundle(Path(folder), pillars, small, yes)
    except (InstallError, OSError) as problem:
        print(f"Bundle problem: {problem}", file=sys.stderr)
        return 2

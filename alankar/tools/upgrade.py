"""'alankar upgrade': update Alankar itself (docs/plan-self-contained.md, part 7). ('alankar update hello.alk' is
something else: it chooses a program's package versions again.)

An installed Alankar keeps each version in a folder of its own, and runs the one named in 'current':

    Alankar/alankar.cmd          (Linux: bin/alankar) the launcher on the PATH: runs versions/<current>/
    Alankar/current              the version in use, such as 0.1.0
    Alankar/previous             the version before the last upgrade ('alankar upgrade --back' goes back to it)
    Alankar/versions/0.1.0/      a release's folder, as alankar/tools/release.py builds it

'alankar upgrade':
1. reads the list of versions published on Alankar's GitHub Releases (versions.toml), and refuses it unless its
   signature (versions.toml.minisig) is right for Alankar's own key (alankar/toolchain/alankar-signing.pub);
2. finds the newest version for this computer that is newer than this one (stable only, or previews too with
   --preview), and shows what changed, its size and its licences, and asks;
3. downloads it, checking its size and the SHA-256 the signed list gives, and unpacks it into versions/;
4. runs the new version's 'alankar doctor --core'; only if that passes does 'current' name the new version. The
   version before stays, so 'alankar upgrade --back' can return to it; older ones are removed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from ..https_trust import https_context

VERSIONS_URL = "https://github.com/hackingnuts-dev/alankar/releases/download/versions/versions.toml"
CURRENT, PREVIOUS, VERSIONS = "current", "previous", "versions"
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-preview\.(\d+))?\Z")


class UpgradeProblem(Exception):
    pass


CANT_CHECK = "Couldn't check for updates: no internet connection? Alankar Sharma is working on it."
NOT_THERE_NOW = ("Couldn't check for updates: the list of versions wasn't there just now (it may be being updated). "
                 "Try again in a minute.")

# (while the list is replaced on GitHub it can be missing, or new with its old signature, for a moment: it is asked
# for again after these pauses, in seconds, before anything is said)
RETRY_PAUSES = (5, 15)


class CantCheck(UpgradeProblem):
    """The list of versions couldn't be fetched at all (no internet, or the server didn't give it). Not a problem
    with this Alankar: it is said kindly, with the reason on a line of its own."""

    def __init__(self, reason: str, words: str = CANT_CHECK):
        super().__init__(words)
        self.reason = reason


# Characters a console, file or pipe in an older code page (cp1252, cp437) can't show, in plain letters instead.
_PLAIN = {"✕": "x", "✖": "x", "✓": "v", "✔": "v", "—": "-", "–": "-",
          "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...", "→": "->",
          "←": "<-", " ": " ", "\N{ROCKET}": ""}


def plain(text: str, encoding: str) -> str:
    """The text as this output can show it: the characters above in plain letters, any other it can't show as ?."""
    try:
        return text.encode(encoding).decode(encoding)
    except (UnicodeEncodeError, LookupError):
        pass
    text = "".join(_PLAIN.get(c, c) for c in text)
    try:
        return text.encode(encoding, "replace").decode(encoding)
    except LookupError:
        return text.encode("ascii", "replace").decode("ascii")


def _sayable(say):
    """say, writing a line its output can't show (a list of versions may have any character, and an older
    Alankar reads whatever it says) in characters it can, instead of stopping."""
    def said(*words, **how):
        try:
            say(*words, **how)
        except UnicodeEncodeError as problem:
            say(*(plain(str(word), problem.encoding) for word in words), **how)
    return said


def latest_text(current: str, encoding: str | None = None) -> str:
    """What 'alankar upgrade' says when this is the newest version. The rocket only where it can be shown: a
    console, file or pipe in an older code page gets the words without it, rather than an error."""
    words = f"You're on the latest version ({current}). Alankar Sharma is working on the next one!"
    encoding = encoding if encoding is not None else (getattr(sys.stdout, "encoding", None) or "ascii")
    try:
        "\N{ROCKET}".encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return words
    return words + " \N{ROCKET}"


def version_order(text: str) -> tuple[int, ...]:
    """0.2.0-preview.1 comes before 0.2.0, which comes before 0.2.1."""
    match = _VERSION.match(text)
    if not match:
        raise UpgradeProblem(f"'{text}' isn't a version (such as 0.2.0, or 0.2.0-preview.1).")
    major, minor, patch, preview = match.groups()
    return int(major), int(minor), int(patch), 0 if preview else 1, int(preview or 0)


def this_system() -> str:
    from ..packs import this_system
    return this_system()


@dataclass
class Download:
    system: str
    name: str
    url: str
    size: int
    installed: int
    sha256: str
    licences: list[str]


@dataclass
class Release:
    version: str
    channel: str
    date: str
    changes: list[str]
    files: list[Download] = field(default_factory=list)

    def for_system(self, system: str) -> Download | None:
        return next((f for f in self.files if f.system == system), None)


def read_list(text: str) -> list[Release]:
    try:
        table = tomllib.loads(text)
    except tomllib.TOMLDecodeError as problem:
        raise UpgradeProblem(f"The list of versions can't be read: {problem}") from None
    releases = []
    for entry in table.get("version", []):
        try:
            release = Release(str(entry["version"]), str(entry["channel"]), str(entry.get("date", "")),
                              [str(c) for c in entry.get("changes", [])])
            version_order(release.version)
            if release.channel not in ("stable", "preview"):
                raise UpgradeProblem(f"{release.version}'s channel is '{release.channel}' (stable or preview).")
            for f in entry.get("file", []):
                if not re.fullmatch(r"[0-9a-f]{64}", str(f["sha256"]).lower()):
                    raise UpgradeProblem(f"{f['name']}'s sha256 in the list isn't a SHA-256.")
                if not re.fullmatch(r"[A-Za-z0-9._-]+", str(f["name"])):
                    raise UpgradeProblem(f"'{f['name']}' isn't a file name the list may give.")
                release.files.append(Download(str(f["system"]), str(f["name"]), str(f["url"]), int(f["size"]),
                                              int(f.get("installed", 0)), str(f["sha256"]).lower(),
                                              [str(x) for x in f.get("licences", [])]))
        except (KeyError, TypeError, ValueError):
            raise UpgradeProblem("An entry in the list of versions is missing its version, channel, or a file's "
                                 "system, name, url, size or sha256.") from None
        releases.append(release)
    return releases


def _read_url(url: str, limit: int = 4_000_000) -> bytes:
    from .install import _AGENT
    request = urllib.request.Request(url, headers={"User-Agent": _AGENT})
    with urllib.request.urlopen(request, timeout=60, context=https_context()) as answer:
        data = answer.read(limit + 1)
    if len(data) > limit:
        raise UpgradeProblem(f"{url} is larger than a list of versions can be.")
    return data


def fetch_list(url: str = VERSIONS_URL, key: str | None = None, say=None) -> list[Release]:
    """The published versions, only if the list's signature is right for Alankar's key (or the key given).

    A list that isn't there (404), or doesn't match its signature, is asked for again after RETRY_PAUSES: while the
    list is replaced on GitHub, for a moment it can be either. Only then is it said."""
    import time
    import urllib.error
    from ..bridges.signatures import SignatureProblem, verify
    from ..packs import ALANKAR_KEY
    if os.environ.get("ALANKAR_OFFLINE"):
        raise UpgradeProblem("Nothing is downloaded while ALANKAR_OFFLINE is set.")
    pauses = list(RETRY_PAUSES)
    while True:
        try:
            listed = _read_url(url)
            signature = _read_url(url + ".minisig", 10_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as problem:
            if problem.code == 404 and pauses:
                _wait(pauses.pop(0), "The list of versions wasn't there", say, time)
                continue
            words = NOT_THERE_NOW if problem.code == 404 else CANT_CHECK
            raise CantCheck(f"the list of versions couldn't be read from {problem.url or url}: {problem}",
                            words) from None
        except (OSError, ValueError) as problem:
            raise CantCheck(f"the list of versions couldn't be read from {url}: {problem}") from None
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch) / "versions.toml"
            copy.write_bytes(listed)
            try:
                verify(copy, signature, key or ALANKAR_KEY.read_text(encoding="utf-8"))
            except SignatureProblem as problem:
                if pauses:
                    _wait(pauses.pop(0), "The list of versions didn't match its signature", say, time)
                    continue
                raise UpgradeProblem(f"The list of versions isn't signed with Alankar's key, so it isn't used: "
                                     f"{problem}") from None
        return read_list(listed.decode("utf-8"))


def _wait(seconds: float, what: str, say, time) -> None:
    if say is not None:
        say(f"{what} (it may be being updated): asking again in {seconds:g} seconds...")
    time.sleep(seconds)


def newest(releases: list[Release], current: str, preview: bool, system: str) -> Release | None:
    """The newest release for this system newer than this one, in the channel asked for."""
    fitting = [r for r in releases if (preview or r.channel == "stable") and r.for_system(system)
               and version_order(r.version) > version_order(current)]
    return max(fitting, key=lambda r: version_order(r.version), default=None)


# --- the installed Alankar ------------------------------------------------------------------------------------------

def install_root(own_folder: Path | None = None) -> Path | None:
    """The installed Alankar's folder (the one with 'current' and versions/), or None if this Alankar wasn't
    installed that way (its source, or a release folder used where it was built)."""
    if own_folder is None:
        from ..own_folder import OWN_FOLDER
        own_folder = OWN_FOLDER
    own_folder = Path(own_folder)
    root = own_folder.parent.parent
    if own_folder.parent.name == VERSIONS and (root / CURRENT).is_file():
        return root
    return None


def current_version(root: Path) -> str:
    return (root / CURRENT).read_text(encoding="utf-8").strip()


def _write(path: Path, text: str) -> None:
    """Write a small file all at once: a reader sees the old text or the new, never half."""
    part = path.with_name(path.name + ".new")
    part.write_text(text, encoding="ascii", newline="")
    os.replace(part, path)


def launcher(version_folder: Path) -> Path:
    return version_folder / ("alankar.cmd" if sys.platform == "win32" else "bin/alankar")


def core_check(version_folder: Path, timeout: float = 900) -> tuple[bool, str]:
    """Run a version's own 'alankar doctor --core': does it work on this computer?"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env["ALANKAR_NO_INPUT"] = "1"
    try:
        done = subprocess.run([str(launcher(version_folder)), "doctor", "--core"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as problem:
        return False, str(problem)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def unpack(archive: Path, version: str, root: Path) -> Path:
    """Unpack a release's .tar.xz (alankar/versions/VERSION/...) into root/versions/VERSION."""
    target = root / VERSIONS / version
    scratch = root / VERSIONS / f".unpacking-{version}"
    shutil.rmtree(scratch, ignore_errors=True)
    try:
        with tarfile.open(archive) as packed:
            packed.extractall(scratch, filter="data")
        inside = scratch / "alankar" / VERSIONS / version
        if not inside.is_dir():
            raise UpgradeProblem(f"{archive.name} doesn't hold Alankar {version} (alankar/versions/{version}).")
        if target.exists():
            shutil.rmtree(target)
        inside.rename(target)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return target


def tidy(root: Path, keep: set[str], say=print) -> None:
    """Remove versions other than those kept (one in use can't be removed on Windows: it stays till next time)."""
    for folder in (root / VERSIONS).iterdir():
        if folder.is_dir() and folder.name not in keep and not folder.name.startswith("."):
            try:
                shutil.rmtree(folder)
                say(f"  removed Alankar {folder.name}")
            except OSError:
                pass


def go_back(root: Path, say=print) -> int:
    previous = (root / PREVIOUS).read_text(encoding="utf-8").strip() if (root / PREVIOUS).is_file() else ""
    if not previous or not (root / VERSIONS / previous).is_dir():
        say("There is no earlier version to go back to.")
        return 1
    now = current_version(root)
    _write(root / CURRENT, previous)
    _write(root / PREVIOUS, now)
    say(f"Alankar {previous} is in use again (instead of {now}). 'alankar upgrade --back' swaps them again.")
    return 0


def upgrade(root: Path, releases: list[Release], current: str, preview: bool = False, check_only: bool = False,
            ask=None, say=print, system: str | None = None) -> int:
    """ask: None (go ahead), False (nobody to ask: only say), or ask(question) -> bool."""
    from .install import Download as Pinned
    from .install import InstallError, _get, size_text
    system = system or this_system()
    release = newest(releases, current, preview, system)
    if release is None:
        say(latest_text(current))
        return 0
    download = release.for_system(system)
    say(f"Alankar {release.version} ({release.channel}{', ' + release.date if release.date else ''}) is "
        f"available; this is {current}.")
    if release.changes:
        say("What changed:")
        for change in release.changes:
            say(f"  - {change}")
    say(f"  {size_text(download.size)} to download" + (f", {size_text(download.installed)} installed"
                                                       if download.installed else ""))
    if download.licences:
        say(f"  licences: {', '.join(download.licences)}")
    if check_only:
        say("To install it: alankar upgrade" + (" --preview" if preview else ""))
        return 0
    if ask is False:
        say("Nothing was changed: there is no one here to ask. To upgrade: alankar upgrade --yes"
            + (" --preview" if preview else ""))
        return 1
    if ask is not None and not ask(f"Upgrade to {release.version}?"):
        say("Nothing was changed.")
        return 1
    pinned = Pinned(download.name, download.url, download.size, download.sha256, what=f"Alankar {release.version}")
    try:
        _get(pinned, say)
    except (InstallError, OSError) as problem:
        say(f"The download failed, and nothing was changed: {problem}")
        return 1
    say(f"Unpacking Alankar {release.version}...")
    folder = unpack(pinned.cached, release.version, root)
    say("Checking it works on this computer ('alankar doctor --core')...")
    ok, said = core_check(folder)
    if not ok:
        say(said)
        shutil.rmtree(folder, ignore_errors=True)
        say(f"Alankar {release.version} didn't pass its check, so Alankar {current} stays in use. Nothing was "
            f"changed.")
        return 1
    _write(root / PREVIOUS, current)
    _write(root / CURRENT, release.version)
    tidy(root, {release.version, current}, say)
    say(f"Alankar {release.version} is in use. Alankar {current} is kept: 'alankar upgrade --back' goes back to it.")
    return 0


def main(preview: bool = False, check_only: bool = False, back: bool = False, yes: bool = False,
         can_ask: bool = False, say=print) -> int:
    say = _sayable(say)
    root = install_root()
    if root is None:
        from ..bridges.linux import in_a_release
        if not in_a_release():
            say("This Alankar runs from its source: update it with git (git pull), not 'alankar upgrade'.")
        else:
            say("This Alankar wasn't installed by its installer or its Linux package, so it can't upgrade itself. "
                "Install the newest one from https://github.com/hackingnuts-dev/alankar/releases.")
        return 1
    if back:
        return go_back(root, say)
    if yes:
        ask = None
    elif not can_ask:
        ask = False
    else:
        def ask(question: str) -> bool:
            try:
                return input(f"{question} (yes or no) ").strip().lower() in ("y", "yes")
            except EOFError:
                return False
    try:
        releases = fetch_list(say=say)
        return upgrade(root, releases, current_version(root), preview, check_only, ask, say)
    except CantCheck as problem:
        say(str(problem))
        say(f"  ({problem.reason})")
        return 1
    except UpgradeProblem as problem:
        say(f"Upgrade problem: {problem}")
        return 1

"""Programs 'alankar run' (and Alankar Studio's Run) has built, kept so the same program runs again at once, without
being built again (and without Windows checking a new file before its first run).

A saved program is used only when everything its build depended on is exactly as it was:
- the program's text, and where it is;
- this Alankar: its version and every one of its own files (an Alankar being worked on never reuses an older
  build), and the Python and LLVM it builds with;
- the build settings (how much it is optimised, for testing or not, what it is built for, this computer's processor
  and its features) and Alankar's settings (the ALANKAR_ variables);
- every other file the build read (files the program uses, its page files, packages, C files) and every folder it
  looked in: each is checked against what it held then.
Anything different: it is built again. A saved program that is missing or damaged (its fingerprint doesn't match)
is built again too, without a word. Only a program that is one file is kept (one that needs DLLs beside it, such as
a game's, is built each time, as before).

They are kept in ~/.alankar/cache/runs, at most LIMIT_MB in all: the ones run longest ago go first.
ALANKAR_RUN_CACHE_MB sets that limit (0: none are kept). 'alankar clear-runs' deletes them all.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import re
import shutil
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

LIMIT_MB = 200
SETTING = "ALANKAR_RUN_CACHE_MB"
MANIFEST = "saved.json"
_NOT_SETTINGS = {"ALANKAR_WORK_FOLDER", SETTING}  # (where work is done, and this limit, change no program)
_PACKAGE = Path(__file__).resolve().parent
_WORD = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')   # (a word of a command line: "in quotes", or without spaces)

_reading: contextvars.ContextVar[set | None] = contextvars.ContextVar("alankar_saved_runs_reading", default=None)
_listening = False


def folder() -> Path:
    from .bridges.build import alankar_home
    return alankar_home() / "cache" / "runs"


def limit_bytes() -> int:
    try:
        megabytes = float(os.environ.get(SETTING, LIMIT_MB))
    except ValueError:
        megabytes = LIMIT_MB
    return max(0, int(megabytes * 1024 * 1024))


def clear() -> tuple[int, int]:
    """Delete every saved program: (how many, how many bytes). One still running is left, and counted out."""
    where = folder()
    count = size = 0
    if where.is_dir():
        for entry in where.iterdir():
            bytes_ = _size(entry)
            shutil.rmtree(entry, ignore_errors=True) if entry.is_dir() else entry.unlink(missing_ok=True)
            if not entry.exists():
                count, size = count + 1, size + bytes_
    return count, size


# --- what a build depends on ---------------------------------------------------------------------------------------

def _alankar_itself() -> str:
    """Alankar's version and its own files (their names, sizes and times: any change to one is a different
    Alankar), and the Python and LLVM it builds with."""
    from . import __version__
    import llvmlite
    digest = hashlib.sha256(f"{__version__}\0{sys.version}\0{llvmlite.__version__}\0".encode())
    for root, folders, files in os.walk(_PACKAGE):
        folders[:] = sorted(f for f in folders if f != "__pycache__")
        for name in sorted(files):
            file = os.path.join(root, name)
            known = os.stat(file)
            digest.update(f"{os.path.relpath(file, _PACKAGE)}\0{known.st_size}\0{known.st_mtime_ns}\0".encode())
    return digest.hexdigest()


def key(source: str, path: Path | None, settings: dict) -> str:
    """Everything known before building that a build depends on, as one fingerprint."""
    from .backend.llvm_backend import this_computer
    everything = {
        "text": source,
        "path": str(Path(path).resolve()) if path else "",
        "alankar": _alankar_itself(),
        "settings": {name: settings[name] for name in sorted(settings)},
        "computer": this_computer()[:2],
        "alankar settings": {name: value for name, value in sorted(os.environ.items())
                             if name.upper().startswith("ALANKAR_") and name.upper() not in _NOT_SETTINGS},
    }
    return hashlib.sha256(json.dumps(everything, sort_keys=True, default=str).encode()).hexdigest()[:40]


def _heard(event: str, args: tuple) -> None:
    """Python's audit hook: while a build is watched, the files it opens to read, the folders it looks in, and the
    files it gives the programs it starts (the linker's C files)."""
    seen = _reading.get()
    if seen is None:
        return
    try:
        if event == "open":
            path, mode, flags = args
            if isinstance(path, (str, bytes, os.PathLike)):
                writing = (any(c in mode for c in "wax+") if isinstance(mode, str)
                           else bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND)))
                if not writing:
                    seen.add(("file", os.fsdecode(path)))
        elif event in ("os.listdir", "os.scandir"):
            if isinstance(args[0], (str, bytes, os.PathLike)):
                seen.add(("folder", os.fsdecode(args[0])))
        elif event == "subprocess.Popen":
            words = args[1] or ()
            if isinstance(words, (str, bytes)):   # (on Windows, already one command line: its words again)
                words = [quoted or bare for quoted, bare in _WORD.findall(os.fsdecode(words))]
            for word in words:
                if isinstance(word, (str, os.PathLike)) and os.path.isfile(word):
                    seen.add(("file", os.fspath(word)))
    except Exception:   # (an odd event is never a reason to stop a build; at worst it isn't recorded)
        pass


def looked_for(path) -> None:
    """A file the build looked for without opening it (a game's picture or sound, checked for before it is built):
    while a build is watched, whether it is there, and what it holds, are part of what the build depended on. So a
    file that was missing and is there now (made by Create the missing pictures and sounds, or put there by hand)
    builds the program again, without the old warning."""
    seen = _reading.get()
    if seen is not None:
        seen.add(("looked for", os.fspath(path)))


@contextmanager
def _watching() -> Iterator[set]:
    global _listening
    if not _listening:
        sys.addaudithook(_heard)
        _listening = True
    seen: set = set()
    token = _reading.set(seen)
    try:
        yield seen
    finally:
        _reading.reset(token)


def _alankars_own(work: Path) -> list[Path]:
    """Folders whose files are Alankar's own, so already in the key: its package, its Python (and LLVM, Zig), the
    work folders, and the libraries in ~/.alankar (each in a folder named by its pinned version). The packs there
    ('alankar pack add') are a program's, so they are checked. (Not the system's temporary folder: a program may be
    there, and the files it uses with it; the build's own files there are gone when it ends, so aren't recorded.)"""
    from .bridges.build import alankar_home
    home = alankar_home()
    own = [_PACKAGE, Path(sys.prefix), Path(sys.base_prefix), work]
    if home.is_dir():
        own += [p for p in home.iterdir() if p.name != "packs"]
    if os.environ.get("ALANKAR_WORK_FOLDER"):
        own.append(Path(os.environ["ALANKAR_WORK_FOLDER"]))
    return [p.resolve() for p in own]


def _depends_on(seen: set, work: Path) -> list[dict]:
    own = _alankars_own(work)
    found: dict[tuple, dict] = {}
    for kind, name in seen:
        try:
            where = Path(name).resolve()
        except (OSError, ValueError):
            continue
        if any(where == o or where.is_relative_to(o) for o in own):
            continue
        if kind == "looked for":   # (missing is worth recording here: its coming later is a change)
            what = _what_is_in("file", where)
            if what is not None:
                found[("file", str(where))] = {"kind": "file", "path": str(where), "holds": what}
            continue
        what = _what_is_in(kind, where)
        if what not in (None, "missing"):   # (gone already: the build's own, such as its object file)
            found[(kind, str(where))] = {"kind": kind, "path": str(where), "holds": what}
    return [found[k] for k in sorted(found)]


def _what_is_in(kind: str, where: Path) -> str | None:
    """A file's fingerprint, or a folder's list of names; 'missing' if it isn't there (its coming later counts as a
    change too)."""
    try:
        if kind == "folder":
            if not where.is_dir():
                return "missing"
            return hashlib.sha256("\0".join(sorted(os.listdir(where))).encode()).hexdigest()
        if not where.is_file():
            return "missing" if not where.exists() else None
        return _fingerprint(where)
    except OSError:
        return None


def _fingerprint(file: Path) -> str:
    digest = hashlib.sha256()
    with open(file, "rb") as reading:
        while block := reading.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


# --- saving and finding ----------------------------------------------------------------------------------------------

def find(this_key: str, name: str) -> tuple[Path, list[str]] | None:
    """The saved program and its build's warnings, if everything is as it was when it was saved; otherwise None
    (and a damaged one is deleted)."""
    entry = folder() / this_key
    try:
        saved = json.loads((entry / MANIFEST).read_text(encoding="utf-8"))
        exe = entry / saved["program"]
        if saved["program"] != name or _fingerprint(exe) != saved["fingerprint"]:
            raise ValueError("damaged")
        for depended in saved["depends on"]:
            if _what_is_in(depended["kind"], Path(depended["path"])) != depended["holds"]:
                return None   # (a file it used has changed: built again, and saved in its place)
        os.utime(entry / MANIFEST)   # (run just now: kept longest)
        return exe, list(saved["warnings"])
    except FileNotFoundError:
        if entry.exists():
            shutil.rmtree(entry, ignore_errors=True)
        return None
    except (OSError, ValueError, KeyError, TypeError):
        shutil.rmtree(entry, ignore_errors=True)
        return None


def build_and_save(this_key: str, build: Callable[[Path], tuple[Path, list[str]]],
                   work: Path) -> tuple[Path, list[str]]:
    """Build (build(folder) -> (the program, its warnings), into that empty folder) while watching what it reads;
    keep it when it is one file. The program to run: the saved one, or, when it isn't kept, the one built."""
    out = work / "built"
    out.mkdir(parents=True, exist_ok=True)
    with _watching() as seen:
        exe, warnings = build(out)
    limit = limit_bytes()
    if limit == 0 or [p.name for p in out.iterdir()] != [exe.name] or exe.stat().st_size > limit:
        return exe, warnings
    try:
        saved = {"program": exe.name, "fingerprint": _fingerprint(exe), "warnings": warnings,
                 "depends on": _depends_on(seen, work)}
        (out / MANIFEST).write_text(json.dumps(saved, indent=1), encoding="utf-8")
        root = folder()
        root.mkdir(parents=True, exist_ok=True)
        landing = root / f"{this_key}.new-{uuid.uuid4().hex[:8]}"
        shutil.move(str(out), landing)
        entry = root / this_key
        if entry.exists():
            shutil.rmtree(entry, ignore_errors=True)
        try:
            os.replace(landing, entry)
        except OSError:   # (the old one is still running somewhere, or another run saved it first: run ours)
            return landing / exe.name, warnings
        _trim(root, limit, keep=entry)
        return entry / exe.name, warnings
    except OSError:   # (it couldn't be saved: run it as built, or, if it was moved half-way, build it again)
        if exe.exists():
            return exe, warnings
        again = work / "again"
        again.mkdir(parents=True, exist_ok=True)
        return build(again)


def _size(entry: Path) -> int:
    if entry.is_file():
        return entry.stat().st_size
    return sum(f.stat().st_size for f in entry.rglob("*") if f.is_file())


def _trim(root: Path, limit: int, keep: Path) -> None:
    """The least recently run go first until they fit in the limit; half-saved leftovers always go."""
    entries = []
    for entry in root.iterdir():
        if ".new-" in entry.name and entry != keep:
            if not (entry / MANIFEST).exists():   # (a save that stopped half-way)
                shutil.rmtree(entry, ignore_errors=True)
                continue
        try:
            used = (entry / MANIFEST).stat().st_mtime
        except OSError:
            used = 0.0
        entries.append((used, _size(entry), entry))
    total = sum(size for _, size, _ in entries)
    for used, size, entry in sorted(entries, key=lambda e: e[0]):
        if total <= limit:
            break
        if entry == keep:
            continue
        shutil.rmtree(entry, ignore_errors=True)
        if not entry.exists():
            total -= size

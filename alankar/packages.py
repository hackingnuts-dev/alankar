"""Packages: Alankar code shared with others, with versions. 'use the shapes package, version 1'.

A package is a folder of Alankar files, kept in a packages folder, one folder for each version:

    my_project/
        game.alk                      use the shapes package, version 1
        alankar.lock                  written by alankar: exactly which versions game.alk was built with
        packages/
            shapes/
                1.0.0/shapes.alk      the file named after the package is the one that is used
                1.2.0/shapes.alk
                2.0.0/shapes.alk

The packages folder is looked for next to the program, then in each folder above it, so programs in one
project share it.

A folder is a project: every program in it shares one alankar.lock, so they all use the same version of each
package. A program that asks for a version the lock file's version doesn't fit (version 1.9, when another
program locked 1.10.0) is refused, rather than quietly changing what the other programs are built with; put
it in a folder of its own, ask for a version that fits, or choose again for the whole folder with
'alankar update'. 'version 1' means the newest 1.x.y there is, 'version 1.2' the newest 1.2.x, and
'version 1.2.3' exactly that one; with no version, the newest of all.

The lock file: the first time a program is built (or run, or tested), the version chosen for each package,
and a fingerprint of its files, are written to alankar.lock in its folder (the project's lock file). From then on that version is used,
even when newer ones arrive, so the program is built the same way every time and on every computer; and if a
locked package's files have changed, that is a mistake, not a surprise. 'alankar update game.alk' chooses the
newest versions again and rewrites the lock file.
"""

from __future__ import annotations

import contextvars
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

LOCK_NAME = "alankar.lock"
FOLDER = "packages"


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def is_version(text: str) -> bool:
    parts = text.split(".")
    return 1 <= len(parts) <= 3 and all(p.isdigit() for p in parts)


def matches(version: str, wanted: str | None) -> bool:
    """Does an exact version (1.2.3) fit what was asked for (1, 1.2, 1.2.3 or None: any)?"""
    if wanted is None:
        return True
    asked = version_key(wanted)
    return version_key(version)[: len(asked)] == asked


def fingerprint(folder: Path) -> str:
    """A fingerprint of every file in a package's version folder: it changes if any of them does."""
    digest = hashlib.sha256()
    for file in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(file.relative_to(folder).as_posix().encode() + b"\0")
        digest.update(file.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return "sha256:" + digest.hexdigest()


def package_folders(start: Path) -> list[Path]:
    """Every packages folder a program in this folder can use, nearest first; then the packs installed with
    'alankar pack add' (packs.py: ~/.alankar/packs)."""
    from .packs import packs_folder
    found = []
    for folder in [start, *start.parents]:
        if (folder / FOLDER).is_dir():
            found.append(folder / FOLDER)
    if packs_folder().is_dir():
        found.append(packs_folder())
    return found


def versions_of(name: str, start: Path) -> list[tuple[str, Path]]:
    """Every version of a package there is, newest first (the nearest packages folder wins a tie)."""
    seen: dict[str, Path] = {}
    for packages in package_folders(start):
        folder = packages / name
        if folder.is_dir():
            for version in folder.iterdir():
                if version.is_dir() and is_version(version.name) and (version / f"{name}.alk").is_file():
                    seen.setdefault(version.name, version)
    return sorted(seen.items(), key=lambda kv: version_key(kv[0]), reverse=True)


@dataclass
class Locked:
    version: str
    fingerprint: str


@dataclass
class Resolver:
    """While one program is read: its lock file, and the version chosen for each package it uses."""
    lock_file: Path | None
    locked: dict[str, Locked] = field(default_factory=dict)
    chosen: dict[str, Locked] = field(default_factory=dict)
    updating: bool = False  # 'alankar update': ignore the lock file and choose the newest

    @classmethod
    def for_program(cls, path: Path | None, updating: bool = False) -> "Resolver":
        lock_file = path.parent / LOCK_NAME if path else None
        resolver = cls(lock_file, updating=updating)
        if lock_file and lock_file.is_file() and not updating:
            for line in lock_file.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) == 3 and not line.startswith("note:") and is_version(parts[1]):
                    resolver.locked[parts[0]] = Locked(parts[1], parts[2])
        return resolver

    def choose(self, name: str, wanted: str | None, start: Path) -> tuple[str, Path] | str:
        """(version, its folder), or why it can't be used (a sentence for the mistake)."""
        there = versions_of(name, start)
        if not there:
            return "missing"
        chosen = self._choose(name, wanted, there)
        if isinstance(chosen, tuple):
            from .packs import is_installed_pack, problem_with
            if is_installed_pack(chosen[1]):
                problem = problem_with(chosen[1])
                if problem:
                    self.chosen.pop(name, None)
                    return f"pack {chosen[0]} {problem}"
        return chosen

    def _choose(self, name: str, wanted: str | None, there: list[tuple[str, Path]]) -> tuple[str, Path] | str:
        locked = self.locked.get(name)
        if locked is not None and matches(locked.version, wanted):
            folder = dict(there).get(locked.version)
            if folder is None:
                return f"locked {locked.version}"
            now = fingerprint(folder)
            if now != locked.fingerprint:
                return f"changed {locked.version}"
            self.chosen[name] = locked
            return locked.version, folder
        if locked is not None and not self.updating:  # another program in this folder (project) locked another
            return f"other {locked.version}"
        fitting = [(v, f) for v, f in there if matches(v, wanted)]
        if not fitting:
            return "no version " + ", ".join(v for v, _ in there)
        version, folder = fitting[0]
        self.chosen[name] = Locked(version, fingerprint(folder))
        return version, folder

    def lock_text(self) -> str:
        """The lock file: what it already holds (other programs in the folder may use other packages), with the
        versions chosen now."""
        every = dict(Resolver.for_program(self.lock_file.parent / "x.alk").locked) if self.lock_file else {}
        every.update(self.chosen)
        lines = ["note: written by alankar: the exact version of each package the programs in this folder are "
                 "built with.", "note: 'alankar update' and a program's name chooses the newest versions again."]
        lines += [f"{name} {locked.version} {locked.fingerprint}" for name, locked in sorted(every.items())]
        return "\n".join(lines) + "\n"

    def write_lock(self) -> bool:
        """Write the lock file if the chosen versions differ from it. True if it was written."""
        if self.lock_file is None or not self.chosen:
            return False
        text = self.lock_text()
        if self.lock_file.is_file() and self.lock_file.read_text(encoding="utf-8") == text:
            return False
        self.lock_file.write_text(text, encoding="utf-8", newline="\n")
        return True


RESOLVER: contextvars.ContextVar[Resolver | None] = contextvars.ContextVar("packages", default=None)

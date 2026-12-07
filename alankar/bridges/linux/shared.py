"""Shared libraries (.so files) that come with Alankar's downloads and builds (LibTorch, OpenCASCADE, ...), for the
programs that use them: which ones a library needs (its ELF DT_NEEDED entries, as pe.needed reads a DLL's imports),
the name a program looks for each by (its SONAME), and putting them beside a program (which finds them there:
alankar/bridges/linux link's $ORIGIN)."""

from __future__ import annotations

import os
import shutil
import struct
import sys
from pathlib import Path

DT_NEEDED, DT_STRTAB, DT_SONAME = 1, 5, 14
PT_LOAD, PT_DYNAMIC = 1, 2


def _dynamic(path: Path) -> tuple[list[str], str]:
    """A 64-bit little-endian ELF file's DT_NEEDED names and its DT_SONAME ("" if it has none)."""
    data = Path(path).read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return [], ""
    ph_at = struct.unpack_from("<Q", data, 32)[0]
    ph_size, ph_count = struct.unpack_from("<HH", data, 54)
    loads, dynamic = [], None
    for i in range(ph_count):
        kind, _, offset, address, _, file_size, _, _ = struct.unpack_from("<IIQQQQQQ", data, ph_at + i * ph_size)
        if kind == PT_LOAD:
            loads.append((address, offset, file_size))
        elif kind == PT_DYNAMIC:
            dynamic = (offset, file_size)
    if dynamic is None:
        return [], ""

    def file_offset(address: int) -> int:
        for start, offset, size in loads:
            if start <= address < start + size:
                return offset + address - start
        return -1

    entries = []
    for at in range(dynamic[0], dynamic[0] + dynamic[1], 16):
        tag, value = struct.unpack_from("<qQ", data, at)
        if tag == 0:
            break
        entries.append((tag, value))
    strings = next((file_offset(value) for tag, value in entries if tag == DT_STRTAB), -1)
    if strings < 0:
        return [], ""

    def text(offset: int) -> str:
        end = data.index(b"\0", strings + offset)
        return data[strings + offset:end].decode("utf-8", "replace")

    needed = [text(value) for tag, value in entries if tag == DT_NEEDED]
    names = [text(value) for tag, value in entries if tag == DT_SONAME]
    return needed, names[0] if names else ""


def needs(path: Path) -> list[str]:
    """The libraries this one names as needed (DT_NEEDED)."""
    return _dynamic(path)[0]


def soname(path: Path) -> str:
    """The name a program linked with this library looks for it by (DT_SONAME), or ""."""
    return _dynamic(path)[1]


def needed(start: Path, folders: list[Path]) -> list[Path]:
    """start, and every library it needs (and they need, and so on) that is in one of these folders, by the name
    it is looked for by; Linux's own (glibc, ...) are left out."""
    known: dict[str, Path] = {}
    for folder in folders:
        for library in sorted(Path(folder).glob("*.so*")):
            if library.is_file():
                known.setdefault(library.name, library)
    result, waiting, seen = [], [Path(start)], set()
    while waiting:
        current = waiting.pop()
        if current.name in seen:
            continue
        seen.add(current.name)
        result.append(current)
        for name in needs(current.resolve()):
            if name in known and name not in seen:
                waiting.append(known[name])
    return result


def place(files: list[Path], folder: Path) -> list[Path]:
    """Put these files in the folder under their own names (a symbolic link's target is put there under the
    link's name), never as a second copy where that can be helped (LibTorch's are 3.3 GB):
      1. a hard link, where the folder is on the same file system as the file (no extra space at all);
      2. otherwise a symbolic link to it (the program then needs the file where it is: to move the program to
         another computer, copy its folder with the links followed, cp -rL);
      3. only where neither can be made, a copy, with a note saying so.
    Ones already there and the same are left alone."""
    placed = []
    for file in files:
        real = Path(file).resolve()
        there = Path(folder) / Path(file).name
        if there.is_symlink() and there.resolve() == real:
            placed.append(there)
            continue
        if there.exists() or there.is_symlink():
            if not there.is_symlink() and there.stat().st_size == real.stat().st_size and \
                    there.stat().st_mtime >= real.stat().st_mtime:
                placed.append(there)
                continue
            there.unlink()
        try:
            os.link(real, there)
        except OSError:
            try:
                os.symlink(real, there)
            except OSError as why:
                shutil.copy2(real, there)
                size = real.stat().st_size / 1e6
                print(f"Note: {real.name} ({size:,.0f} MB) was copied next to the program, because {folder} "
                      f"allows neither a hard link nor a symbolic link to it ({why.strerror}). The copy takes that "
                      f"much more space.", file=sys.stderr)
        placed.append(there)
    return placed

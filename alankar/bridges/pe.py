"""Which DLLs a Windows program or DLL loads: read from its import tables (the normal one and the delay-load
one), so a built program can be given exactly the libraries it needs, and no more."""

from __future__ import annotations

import struct
from pathlib import Path


def imports(path: Path) -> list[str]:
    """The names of the DLLs this file imports, as written in it (e.g. 'c10.dll')."""
    data = Path(path).read_bytes()
    if data[:2] != b"MZ":
        raise ValueError(f"{path} isn't a Windows program or DLL")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"{path} isn't a Windows program or DLL")
    sections_count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    optional = pe + 24
    magic = struct.unpack_from("<H", data, optional)[0]
    directories = optional + (112 if magic == 0x20B else 96)  # PE32+ (64-bit) or PE32
    sections = []
    for i in range(sections_count):
        at = optional + optional_size + 40 * i
        size, address, raw_size, raw_at = struct.unpack_from("<IIII", data, at + 8)
        sections.append((address, max(size, raw_size), raw_at))

    def offset(rva: int) -> int:
        for address, size, raw_at in sections:
            if address <= rva < address + size:
                return rva - address + raw_at
        raise ValueError(f"{path}: an address outside every section")

    def name_at(rva: int) -> str:
        start = offset(rva)
        return data[start:data.index(b"\0", start)].decode("ascii", "replace")

    found: list[str] = []
    import_rva, _ = struct.unpack_from("<II", data, directories + 8 * 1)   # the import table
    if import_rva:
        at = offset(import_rva)
        while True:
            name_rva = struct.unpack_from("<I", data, at + 12)[0]
            if name_rva == 0:
                break
            found.append(name_at(name_rva))
            at += 20
    delay_rva, _ = struct.unpack_from("<II", data, directories + 8 * 13)  # the delay-load table
    if delay_rva:
        at = offset(delay_rva)
        while True:
            name_rva = struct.unpack_from("<I", data, at + 4)[0]
            if name_rva == 0:
                break
            found.append(name_at(name_rva))
            at += 32
    return found


def needed(start: Path, folders: list[Path]) -> list[Path]:
    """start, and every DLL it needs (and they need, and so on) that is in one of these folders; DLLs found
    elsewhere (Windows' own) are left out."""
    known = {}
    for folder in folders:
        for dll in folder.glob("*.dll"):
            known.setdefault(dll.name.lower(), dll)
    result, waiting, seen = [], [Path(start)], set()
    while waiting:
        current = waiting.pop()
        if current.name.lower() in seen:
            continue
        seen.add(current.name.lower())
        result.append(current)
        for name in imports(current):
            if name.lower() in known and name.lower() not in seen:
                waiting.append(known[name.lower()])
    return result

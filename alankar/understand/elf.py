"""Reading a 64-bit Linux program (an ELF file), into the same Program as a Windows one (program.py): its sections,
the Linux libraries it is linked with (none, for one static file), where its functions are (the .eh_frame unwind
table: Linux's .pdata), and, for a program Alankar built, the table Alankar's runtime leaves in it (the .alankar
section: alankar/bridges/linux/outline_names.h), which names the runtime's functions the program calls (Windows'
names, as Alankar's Linux runtime has them), where its own steps start, and which Alankar made it."""

from __future__ import annotations

import struct
from pathlib import Path

from ..errors import AlankarError

SHF_ALLOC, SHF_EXECINSTR, SHT_NOBITS = 0x2, 0x4, 8
R_X86_64_RELATIVE = 8
RUNTIME = "Alankar's runtime for Linux"


def read_elf(path: Path, data: bytes):
    from .program import Import, Program, Section, _entropy
    if len(data) < 64 or data[4] != 2 or data[5] != 1:
        raise AlankarError(f"{path.name} is a 32-bit or big-endian Linux program; these tools read 64-bit Linux "
                           f"programs (x86-64), as Alankar builds.")
    kind, machine = struct.unpack_from("<HH", data, 16)
    if machine != 62:
        raise AlankarError(f"{path.name} isn't an x86-64 program; these tools read 64-bit Linux programs (x86-64), "
                           f"as Alankar builds.")
    if kind not in (2, 3):  # (an executable, or a position-independent one)
        raise AlankarError(f"{path.name} is a Linux object or core file, not a program.")
    entry, ph_at, sh_at = struct.unpack_from("<QQQ", data, 24)
    ph_size, ph_count, sh_size, sh_count, names_index = struct.unpack_from("<HHHHH", data, 54)

    # sections (by their headers: -s takes away symbols, not these)
    raw_sections = []
    for i in range(sh_count):
        at = sh_at + i * sh_size
        if at + 64 > len(data):
            raise AlankarError(f"{path.name} is damaged: its sections go past its end.")
        name, kind_, flags, address, offset, size = struct.unpack_from("<IIQQQQ", data, at)
        raw_sections.append((name, kind_, flags, address, offset, size))
    if not raw_sections:
        packed = b"UPX!" in data[:4096]
        raise AlankarError(f"{path.name} is packed or protected: {'it was packed with UPX' if packed else 'it has '
                           'no section table'}.",
                           why="Its real code is hidden until it runs. Alankar's tools read programs as they are, "
                               "and don't take protections apart, even on your own programs.",
                           fix="Examine the program as it was built, before it was packed.")
    _, _, _, _, names_offset, names_size = raw_sections[names_index]

    def section_name(offset: int) -> str:
        start = names_offset + offset
        return data[start:data.index(b"\0", start)].decode("ascii", "replace")

    sections, by_name = [], {}
    for name_at, kind_, flags, address, offset, size in raw_sections:
        name = section_name(name_at)
        by_name[name] = (kind_, flags, address, offset, size)
        if not flags & SHF_ALLOC or address == 0:
            continue
        file_size = 0 if kind_ == SHT_NOBITS else size
        raw = data[offset:offset + file_size]
        sections.append(Section(name, address, size, offset, file_size, bool(flags & SHF_EXECINSTR),
                                _entropy(raw[:1 << 20])))
    loads = [struct.unpack_from("<IIQQ", data, ph_at + i * ph_size) for i in range(ph_count)]
    base = min((vaddr for kind_, _, _, vaddr in loads if kind_ == 1), default=0)
    program = Program(path, data, base, entry, sections, {}, {}, [])
    program.kind = "elf"

    # pointers the dynamic linker fills in when the program starts (a position-independent program's): their values
    relocated: dict[int, int] = {}
    for name in (".rela.dyn",):
        if name in by_name:
            _, _, _, offset, size = by_name[name]
            for k in range(size // 24):
                where, info, addend = struct.unpack_from("<QQq", data, offset + 24 * k)
                if info & 0xFFFFFFFF == R_X86_64_RELATIVE:
                    relocated[where] = addend

    def pointer_at(address: int) -> int:
        if address in relocated:
            return relocated[address]
        raw = program.bytes_at(address, 8)
        return struct.unpack("<Q", raw)[0] if len(raw) == 8 else 0

    def c_text(address: int) -> str | None:
        raw = program.bytes_at(address, 512)
        end = raw.find(b"\0")
        return raw[:end].decode("utf-8", "replace") if end > 0 else None

    # the libraries it is linked with (DT_NEEDED), and the ones it calls through the PLT, by their slots
    dynamic_names = by_name.get(".dynstr")
    if ".dynamic" in by_name and dynamic_names:
        _, _, _, offset, size = by_name[".dynamic"]
        for k in range(size // 16):
            tag, value = struct.unpack_from("<qQ", data, offset + 16 * k)
            if tag == 0:
                break
            if tag == 1:  # DT_NEEDED
                start = dynamic_names[3] + value
                program.libraries.append(data[start:data.index(b"\0", start)].decode("ascii", "replace"))
    if ".rela.plt" in by_name and ".dynsym" in by_name and dynamic_names:
        _, _, _, offset, size = by_name[".rela.plt"]
        _, _, _, symbols, _ = by_name[".dynsym"]
        for k in range(size // 24):
            slot, info, _ = struct.unpack_from("<QQq", data, offset + 24 * k)
            name_offset = struct.unpack_from("<I", data, symbols + 24 * (info >> 32))[0]
            start = dynamic_names[3] + name_offset
            name = data[start:data.index(b"\0", start)].decode("ascii", "replace")
            program.imports[slot] = Import(_library_of(name, program.libraries), name, slot)

    # functions: .eh_frame's entries
    if ".eh_frame" in by_name:
        _, _, address, offset, size = by_name[".eh_frame"]
        program.function_ranges = _eh_frame(data[offset:offset + size], address)

    # Alankar's table
    if ".alankar" in by_name:
        _, _, address, _, size = by_name[".alankar"]
        for k in range(size // 16):
            name = c_text(pointer_at(address + 16 * k))
            target = pointer_at(address + 16 * k + 8)
            if not name or not target:
                continue
            if name == "about":
                program.about["Comments"] = c_text(target) or ""
            elif name == "main":
                program.main_address = target
            else:
                program.named[target] = name

    # Linux's own libraries it loads when it first calls one of their functions (alankar/bridges/linux/lazy.py):
    # each function's name, trampoline, slot and library
    if ".alankar_lazy" in by_name:
        _, _, address, _, size = by_name[".alankar_lazy"]
        for k in range(size // 32):
            name = c_text(pointer_at(address + 32 * k))
            trampoline, slot = pointer_at(address + 32 * k + 8), pointer_at(address + 32 * k + 16)
            library = c_text(pointer_at(address + 32 * k + 24))
            if not name or not library:
                continue
            if library not in program.libraries:
                program.libraries.append(library)
                program.loaded_when_used.add(library)
            program.imports[slot] = Import(library, name, slot)
            program.named[trampoline] = name
    return program


def _library_of(name: str, libraries: list[str]) -> str:
    """Which library a function comes from (ELF doesn't say, only which libraries are needed): a good guess."""
    for prefix, library in (("gtk_", "libgtk-4.so.1"), ("g_", "libglib-2.0.so.0"), ("pa_", "libpulse.so.0")):
        if name.startswith(prefix):
            for found in libraries:
                if found.startswith(library.split(".so")[0]):
                    return found
    return "libc.so.6" if "libc.so.6" in libraries else (libraries[0] if libraries else "a library")


def _uleb(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value, at


def _sleb(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            if byte & 0x40:
                value -= 1 << shift
            return value, at


def _encoded(data: bytes, at: int, encoding: int, here: int) -> tuple[int, int]:
    """A pointer in .eh_frame, in one of DWARF's encodings (the low four bits: its size; 0x10: from here)."""
    form = encoding & 0x0F
    if form == 0x0B:      # sdata4
        value, size = struct.unpack_from("<i", data, at)[0], 4
    elif form == 0x03:    # udata4
        value, size = struct.unpack_from("<I", data, at)[0], 4
    elif form in (0x04, 0x0C, 0x00):  # udata8, sdata8, absptr
        value, size = struct.unpack_from("<q" if form == 0x0C else "<Q", data, at)[0], 8
    elif form == 0x02:    # udata2
        value, size = struct.unpack_from("<H", data, at)[0], 2
    elif form == 0x0A:    # sdata2
        value, size = struct.unpack_from("<h", data, at)[0], 2
    else:
        raise ValueError(f"pointer encoding {encoding:#x}")
    if encoding & 0x70 == 0x10:  # pcrel
        value += here
    return value & 0xFFFFFFFFFFFFFFFF, at + size


def _eh_frame(frame: bytes, address: int) -> list[tuple[int, int]]:
    """Each function's (start, end), from the unwind table's FDEs (and their CIEs' pointer encodings)."""
    encodings: dict[int, int] = {}
    ranges = []
    at = 0
    while at + 8 <= len(frame):
        length = struct.unpack_from("<I", frame, at)[0]
        if length == 0:
            break
        start = at
        at += 4
        if length == 0xFFFFFFFF:
            length = struct.unpack_from("<Q", frame, at)[0]
            at += 8
        end = at + length
        id_at = at
        cie_pointer = struct.unpack_from("<I", frame, at)[0]
        at += 4
        try:
            if cie_pointer == 0:  # a CIE: how its FDEs are written
                version = frame[at]
                at += 1
                augmentation_end = frame.index(b"\0", at)
                augmentation = frame[at:augmentation_end].decode("ascii", "replace")
                at = augmentation_end + 1
                _, at = _uleb(frame, at)
                _, at = _sleb(frame, at)
                if version == 1:
                    at += 1
                else:
                    _, at = _uleb(frame, at)
                encoding = 0x00
                if augmentation.startswith("z"):
                    _, at = _uleb(frame, at)
                    for letter in augmentation[1:]:
                        if letter == "R":
                            encoding = frame[at]
                            at += 1
                        elif letter == "P":
                            personality = frame[at]
                            _, at = _encoded(frame, at + 1, personality & 0x7F, address + at + 1)
                        elif letter == "L":
                            at += 1
                        else:
                            break
                encodings[start] = encoding
            else:  # an FDE: one function
                cie = id_at - cie_pointer
                encoding = encodings.get(cie, 0x1B)
                begin, at = _encoded(frame, at, encoding, address + at)
                size, at = _encoded(frame, at, encoding & 0x0F, 0)
                if begin and size:
                    ranges.append((begin, begin + size))
        except (ValueError, IndexError, struct.error):
            pass  # (an entry this reader doesn't know: its function is found by the calls made to it)
        at = end
    return sorted(set(ranges))

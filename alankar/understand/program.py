"""Reading a 64-bit Windows program (a PE file): its sections, what it imports from Windows, what it exports, where
its functions are (the .pdata exception table), its version information, whether it is signed, and whether its code
looks packed (hidden until it runs). A 64-bit Linux program (ELF) is read into the same Program by elf.py."""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import AlankarError


@dataclass(frozen=True)
class Section:
    name: str
    address: int          # where it is when the program runs (an absolute address)
    size: int             # its size when the program runs
    file_offset: int
    file_size: int
    executable: bool
    entropy: float        # how random its bytes look, 0 to 8 (packed or encrypted code is close to 8)


@dataclass(frozen=True)
class Import:
    library: str          # KERNEL32.dll
    name: str             # WriteFile (or "#12" for one imported by number)
    slot: int             # the absolute address of its slot in the import address table


@dataclass
class Program:
    path: Path
    data: bytes
    base: int                                   # where the program is loaded (0x140000000 usually)
    entry: int                                  # where Windows starts it
    sections: list[Section]
    imports: dict[int, Import]                  # by the address of their slot
    exports: dict[int, str]                     # by address
    function_ranges: list[tuple[int, int]]      # from .pdata: (start, end), chained pieces joined to their parent
    about: dict[str, str] = field(default_factory=dict)   # the version information's strings
    signed: bool = False                        # it carries an Authenticode signature
    kind: str = "pe"                            # "pe" (Windows) or "elf" (Linux)
    libraries: list[str] = field(default_factory=list)    # (Linux) the libraries it is linked with
    loaded_when_used: set[str] = field(default_factory=set)  # (Linux) those of them it loads when it first uses one
    named: dict[int, str] = field(default_factory=dict)   # (Linux) Alankar's runtime's functions, by address
    main_address: int | None = None             # (Linux) where the program's own steps start, as it says

    # --- reading bytes at an address ---------------------------------------------------------------------------

    def section_at(self, address: int) -> Section | None:
        return next((s for s in self.sections if s.address <= address < s.address + max(s.size, s.file_size)),
                    None)

    def bytes_at(self, address: int, count: int) -> bytes:
        section = self.section_at(address)
        if section is None:
            return b""
        offset = address - section.address
        if offset >= section.file_size:
            return b""
        start = section.file_offset + offset
        return self.data[start:start + min(count, section.file_size - offset)]

    def text_at(self, address: int, longest: int = 400) -> str | None:
        """The text (UTF-8, ending with a zero byte) at this address in a data section, if there is readable text
        there: at least two characters, no control characters but new lines and tabs."""
        section = self.section_at(address)
        if section is None or section.executable:
            return None
        raw = self.bytes_at(address, longest + 1)
        end = raw.find(b"\0")
        if end < 2:
            return None
        try:
            text = raw[:end].decode("utf-8")
        except UnicodeDecodeError:
            return None
        if any(ord(c) < 32 and c not in "\n\t\r" for c in text):
            return None
        letters = sum(c.isalnum() or c in " .,:;!?'\"()-/%" for c in text)
        if letters < len(text) * 0.6:
            return None
        return text

    @property
    def made_by_alankar(self) -> str | None:
        """'Made with Alankar 0.3.0' (its version information says so), or None."""
        said = self.about.get("Comments", "")
        return said if said.startswith("Made with Alankar") else None

    @property
    def code(self) -> Section:
        if self.kind == "elf":
            return next((s for s in self.sections if s.name == ".text"), None) or                 next(s for s in self.sections if s.executable)
        return next(s for s in self.sections if s.executable)

    @property
    def system(self) -> str:
        return "Linux" if self.kind == "elf" else "Windows"

    def packed_reason(self) -> str | None:
        """Why the program looks packed or protected (its code hidden until it runs), or None."""
        names = {s.name.lower() for s in self.sections}
        for marker, who in ((".upx", "UPX"), ("upx0", "UPX"), ("upx1", "UPX"), (".vmp0", "VMProtect"),
                            (".vmp1", "VMProtect"), (".themida", "Themida"), (".enigma1", "Enigma"),
                            (".aspack", "ASPack"), (".petite", "Petite"), (".mpress1", "MPRESS")):
            if marker in names:
                return f"it was packed with {who}"
        for s in self.sections:
            if s.executable and s.file_size == 0 and s.size > 0:
                return f"its code section {s.name} is empty in the file and filled in when it runs"
            if s.executable and s.file_size > 4096 and s.entropy > 7.4:
                return (f"its code section {s.name} looks encrypted or compressed (its bytes are as random as "
                        f"{s.entropy:.2f} bits in 8)")
        return None


def _entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in counts if c)


def read_program(path: Path) -> Program:
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as problem:
        raise AlankarError(f"I couldn't read {path}: {problem.strerror or problem}.") from None
    if data[:4] == b"ELF":
        from .elf import read_elf
        return read_elf(path, data)
    if data[:2] != b"MZ" or len(data) < 0x40:
        raise AlankarError(f"{path.name} isn't a Windows or Linux program.",
                           why="A Windows program starts with the letters MZ, and a Linux one with ELF.")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise AlankarError(f"{path.name} isn't a Windows program.")
    machine, count = struct.unpack_from("<HH", data, pe + 4)
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    optional = pe + 24
    if struct.unpack_from("<H", data, optional)[0] != 0x20B or machine != 0x8664:
        raise AlankarError(f"{path.name} is a 32-bit or non-Intel program; these tools read 64-bit Windows "
                           f"programs (x86-64), as Alankar builds.")
    entry_rva = struct.unpack_from("<I", data, optional + 16)[0]
    base = struct.unpack_from("<Q", data, optional + 24)[0]
    directories = optional + 112

    def directory(index: int) -> tuple[int, int]:
        return struct.unpack_from("<II", data, directories + 8 * index)

    sections = []
    for i in range(count):
        at = optional + optional_size + 40 * i
        name = data[at:at + 8].rstrip(b"\0").decode("ascii", "replace")
        size, rva, raw_size, raw_at = struct.unpack_from("<IIII", data, at + 8)
        flags = struct.unpack_from("<I", data, at + 36)[0]
        raw = data[raw_at:raw_at + raw_size]
        sections.append(Section(name, base + rva, size, raw_at, raw_size, bool(flags & 0x20000000),
                                _entropy(raw[:1 << 20])))
    program = Program(path, data, base, base + entry_rva, sections, {}, {}, [])

    def at(rva: int) -> int:
        """The offset in the file of a relative address."""
        for s in sections:
            if s.address - base <= rva < s.address - base + max(s.size, s.file_size):
                return rva - (s.address - base) + s.file_offset
        raise AlankarError(f"{path.name} is damaged: an address outside every section.")

    def name_at(rva: int) -> str:
        start = at(rva)
        return data[start:data.index(b"\0", start)].decode("ascii", "replace")

    # imports: each library's names, and the slots in the import address table Windows fills in
    import_rva, _ = directory(1)
    if import_rva:
        entry = at(import_rva)
        while True:
            names_rva, _, _, library_rva, slots_rva = struct.unpack_from("<IIIII", data, entry)
            if library_rva == 0:
                break
            library = name_at(library_rva)
            table = at(names_rva or slots_rva)
            k = 0
            while True:
                value = struct.unpack_from("<Q", data, table + 8 * k)[0]
                if value == 0:
                    break
                name = f"#{value & 0xFFFF}" if value >> 63 else name_at((value & 0x7FFFFFFF) + 2)
                slot = base + slots_rva + 8 * k
                program.imports[slot] = Import(library, name, slot)
                k += 1
            entry += 20

    # exports (a program rarely has any; a DLL does)
    export_rva, _ = directory(0)
    if export_rva:
        e = at(export_rva)
        functions_count, names_count, functions_rva, names_rva, ordinals_rva = struct.unpack_from(
            "<IIIII", data, e + 20)
        for k in range(names_count):
            name = name_at(struct.unpack_from("<I", data, at(names_rva) + 4 * k)[0])
            ordinal = struct.unpack_from("<H", data, at(ordinals_rva) + 2 * k)[0]
            program.exports[base + struct.unpack_from("<I", data, at(functions_rva) + 4 * ordinal)[0]] = name

    # functions: .pdata's entries, each (start, end, unwind information); a chained piece belongs to its parent
    pdata_rva, pdata_size = directory(3)
    if pdata_rva:
        p = at(pdata_rva)
        parent_of: dict[int, int] = {}
        pieces: list[tuple[int, int, int]] = []
        for k in range(pdata_size // 12):
            begin, end, unwind = struct.unpack_from("<III", data, p + 12 * k)
            if begin == 0 and end == 0:
                continue
            pieces.append((begin, end, unwind))
        starts = {begin for begin, _, _ in pieces}
        for begin, end, unwind in pieces:
            info = at(unwind & ~1)
            flags = data[info] >> 3
            if flags & 0x4:  # UNW_FLAG_CHAININFO: this piece continues another function
                codes = data[info + 2]
                chained = info + 4 + 2 * (codes + (codes & 1))
                parent = struct.unpack_from("<I", data, chained)[0]
                while parent in parent_of:
                    parent = parent_of[parent]
                if parent in starts:
                    parent_of[begin] = parent
        joined: dict[int, int] = {}
        for begin, end, _ in pieces:
            owner = parent_of.get(begin, begin)
            joined[owner] = max(joined.get(owner, 0), end)
        program.function_ranges = sorted((base + b, base + e) for b, e in joined.items())

    program.about = _version_strings(data)
    security_rva, security_size = directory(4)  # (a file offset, not an address: the signature isn't loaded)
    program.signed = bool(security_rva and security_size)
    return program


def _version_strings(data: bytes) -> dict[str, str]:
    """The version information's strings (ProductName, FileDescription, Comments, ...), found by their UTF-16 keys."""
    found = {}
    for key in ("CompanyName", "FileDescription", "FileVersion", "ProductName", "ProductVersion", "Comments",
                "OriginalFilename", "LegalCopyright"):
        marker = key.encode("utf-16-le") + b"\0\0"
        at = data.rfind(marker)
        if at < 0:
            continue
        at += len(marker)
        at += (-at) % 4  # (each value starts on a 4-byte boundary)
        end = at
        while end + 1 < len(data) and data[end:end + 2] != b"\0\0":
            end += 2
        value = data[at:end].decode("utf-16-le", "replace").strip()
        if value:
            found[key] = value
    return found

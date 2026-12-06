"""C functions of your own, in a program for Linux: 'use the C function cube from maths.o, which takes ...'.

On Windows such a function's file is a .obj or a .lib (Microsoft's COFF), handed to the linker as it is. A program
for Linux is built from .o and .a files made for Linux (ELF, x86-64), and each one is read here first, so that what
can go wrong is said plainly, by the line that names the file, rather than by the linker:

    a file made for Windows, or for another processor, or that isn't an object file at all
    a function the file doesn't have (with the ones it does have)
    something the file calls that isn't in it, nor in the other files named, nor in the C library

A program for Linux is one static file, linked with musl (alankar/bridges/linux), which runs on any Linux. A .o
made by Zig for musl, or by a C compiler that calls only the standard C functions, links into it as it is. A file
that calls something only Linux's own C library (glibc) has (gnu_get_libc_version, or __printf_chk from gcc's
_FORTIFY_SOURCE, or __isoc23_strtol from a C23 compiler) makes the program a glibc one instead, linked
dynamically, which a note on its line says: it then runs on Linux computers with this glibc or newer, and it can
be built only on Linux (where glibc is), not from Windows.
"""

from __future__ import annotations

import functools
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ...errors import AlankarError

MACHINES = {3: "32-bit x86", 40: "ARM (32-bit)", 183: "ARM (64-bit, AArch64)", 243: "RISC-V", 8: "MIPS",
            20: "PowerPC", 21: "PowerPC (64-bit)", 22: "IBM Z"}
X86_64 = 62
COFF_MACHINES = {0x8664, 0x14C, 0xAA64, 0x1C4, 0x0}
# made by the linker itself, which an object file may refer to (gcc's -fPIC code: _GLOBAL_OFFSET_TABLE_)
LINKER_MADE = {"_GLOBAL_OFFSET_TABLE_", "_DYNAMIC", "__ehdr_start", "__dso_handle", "_end", "_edata", "__bss_start",
               "__executable_start", "_etext", "__init_array_start", "__init_array_end", "__fini_array_start",
               "__fini_array_end", "_init", "_fini"}


@dataclass
class Part:
    """One object file (a .o, or a member of a .a): the functions and values it has, and what it calls."""
    defined: set = field(default_factory=set)
    undefined: set = field(default_factory=set)   # (needed: weak references, which may stay missing, are left out)


@dataclass
class ObjectFile:
    path: Path
    parts: list           # one Part for a .o; one per member for a .a
    problem: str = ""     # why it can't be used ("" when it can)
    why: str = ""
    archive: bool = False

    @property
    def defined(self) -> set:
        return set().union(*(p.defined for p in self.parts)) if self.parts else set()


def _elf_symbols(data: bytes, dynamic: bool = False) -> tuple[str, Part | None]:
    """An ELF file's symbols: ("", Part), or (what is wrong, None)."""
    if len(data) < 64:
        return "it is too short to be an object file", None
    if data[4] != 2:
        return "it was made for 32-bit computers, not for x86-64, which programs for Linux are built for", None
    if data[5] != 1:
        return "it was made for a big-endian processor, not for x86-64", None
    kind, machine = struct.unpack_from("<HH", data, 16)
    if machine != X86_64:
        return (f"it was made for another kind of processor ({MACHINES.get(machine, f'machine {machine}')}), not for "
                f"x86-64, which programs for Linux are built for"), None
    if kind == 3 and not dynamic:
        return "it is a shared library (.so), not an object file: C functions are built in from .o and .a files", None
    if kind != 1 and not dynamic:
        return "it is a program, not an object file", None
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum = struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)]
    part = Part()
    wanted = 11 if dynamic else 2  # SHT_DYNSYM, SHT_SYMTAB
    for _, kind_, _, _, offset, size, link, _, _, entsize in sections:
        if kind_ != wanted or not entsize:
            continue
        names_at, names_size = sections[link][4], sections[link][5]
        names = data[names_at:names_at + names_size]
        for i in range(1, size // entsize):
            name_at, info, _, shndx = struct.unpack_from("<IBBH", data, offset + i * entsize)
            bind, what = info >> 4, info & 0xF
            if bind == 0 or what in (3, 4):  # (local; a section's or a file's name)
                continue
            name = names[name_at:names.index(b"\0", name_at)].decode("utf-8", "replace")
            if not name:
                continue
            if shndx != 0:
                part.defined.add(name)
            elif bind != 2:  # (a weak reference may stay missing)
                part.undefined.add(name)
    return "", part


def _archive_members(data: bytes):
    """Each member of an ar archive (a .a or a .lib): (name, bytes)."""
    at, long_names = 8, b""
    while at + 60 <= len(data):
        header = data[at:at + 60]
        name = header[:16].decode("ascii", "replace").rstrip()
        try:
            size = int(header[48:58].decode("ascii").strip())
        except ValueError:
            return
        body = data[at + 60:at + 60 + size]
        at += 60 + size + (size & 1)
        if name == "//":
            long_names = body
            continue
        if name in ("/", "/SYM64/", "__.SYMDEF", "__.SYMDEF SORTED"):
            continue
        if name.startswith("/") and name[1:].isdigit():
            start = int(name[1:])
            name = long_names[start:long_names.find(b"\n", start)].decode("utf-8", "replace").rstrip("/")
        elif name.startswith("#1/"):  # (BSD: the name is the start of the body)
            length = int(name[3:])
            name, body = body[:length].rstrip(b"\0").decode("utf-8", "replace"), body[length:]
        yield name.rstrip("/"), body


def _is_coff(data: bytes) -> bool:
    if len(data) < 20:
        return False
    machine, sections = struct.unpack_from("<HH", data, 0)
    if machine == 0 and sections == 0xFFFF:  # (an import object, or a big one: /bigobj)
        return True
    return machine in COFF_MACHINES and machine != 0 and 0 < sections < 0x8000


WINDOWS = ("it was made for Windows (it is a Microsoft object file, COFF), and a program for Linux is built from "
           "files made for Linux (ELF, x86-64)")


@functools.lru_cache(maxsize=64)
def _read(path: str, stamp: tuple) -> ObjectFile:
    data = Path(path).read_bytes()
    found = ObjectFile(Path(path), [])
    if data[:4] == b"\x7fELF":
        found.problem, part = _elf_symbols(data)
        found.parts = [part] if part else []
    elif data[:8] == b"!<arch>\n":
        found.archive = True
        members = list(_archive_members(data))
        coff = 0
        for name, body in members:
            if body[:4] == b"\x7fELF":
                problem, part = _elf_symbols(body)
                if problem:
                    found.problem = f"its member {name} isn't right: {problem}"
                    break
                found.parts.append(part)
            elif _is_coff(body):
                coff += 1
        if not found.problem and coff and not found.parts:
            found.problem = WINDOWS
        elif not found.problem and not found.parts:
            found.problem = "it is an archive with no object files for Linux in it"
    elif data[:8] == b"!<thin>\n":
        found.problem = ("it is a thin archive, which only names its object files: make it with 'ar rcs' (not "
                         "'ar rcsT'), so they are inside it")
    elif data[:4] == b"BC\xc0\xde":
        found.problem = "it is LLVM bitcode (made with -flto), not machine code: build it without -flto"
    elif _is_coff(data):
        found.problem = WINDOWS
    else:
        found.problem = "it isn't an object file I can read (a .o made for Linux, or a .a of them)"
    return found


def read_object_file(path: Path) -> ObjectFile:
    path = Path(path)
    status = path.stat()
    return _read(str(path), (status.st_mtime_ns, status.st_size))


@functools.cache
def musl_symbols() -> frozenset:
    """Everything the C library programs for Linux are built with (musl, from Zig) has: its list of them."""
    try:
        import ziglang
    except ImportError:
        return frozenset()
    listed = Path(ziglang.__file__).parent / "lib" / "libc" / "musl" / "libc.S"
    if not listed.exists():
        return frozenset()
    return frozenset(re.findall(r"^\.(?:globl|weak)\s+(\S+)", listed.read_text(encoding="utf-8", errors="replace"),
                                re.MULTILINE))


@functools.cache
def glibc_symbols() -> frozenset:
    """What Linux's own C library (glibc: libc.so.6 and libm.so.6) has, on Linux; nothing elsewhere."""
    if not sys.platform.startswith("linux"):
        return frozenset()
    from . import SYSTEM_LIBRARY_FOLDERS
    found: set = set()
    for name in ("libc.so.6", "libm.so.6"):
        for folder in SYSTEM_LIBRARY_FOLDERS:
            library = Path(folder) / name
            if library.is_file():
                _, part = _elf_symbols(library.read_bytes(), dynamic=True)
                if part:
                    found |= part.defined
                break
    return frozenset(found)


@dataclass
class _Use:
    line: object
    function: str
    file: Path
    written: str


def _uses(program) -> list[_Use]:
    """Each 'use the C function ... from FILE' line of the program (and of the files it uses)."""
    from ...checker.bare_metal import _nodes
    from ...reader.tree import UseC
    files = [Path(f) for f in program.c_files]
    found = []
    for node in _nodes(program.sentences, "linux"):
        function = getattr(node, "function", None) if isinstance(node, UseC) else None
        if function is None or not function.library or function.bridged:
            continue
        written = Path(function.library)
        same = [f for f in files if f.name == written.name]
        matching = [f for f in same if f.as_posix().endswith(written.as_posix().lstrip("./"))] or same
        if matching:
            found.append(_Use(node.line, function.name, matching[0], function.library))
    return found


def _short(names) -> str:
    names = sorted(names)
    return ", ".join(names[:12]) + (f" and {len(names) - 12} more" if len(names) > 12 else "")


ZIG_FIX = ("Build it for Linux, for example with Zig, which Alankar already has: python -m ziglang cc -target "
           "x86_64-linux-musl -O2 -c maths.c -o maths.o (or make a .a of several with python -m ziglang ar rcs).")


def _resolve(program) -> tuple[dict, list, dict]:
    """Every C function's file read and checked (a plain mistake, by its line, if one can't be used): what the
    program calls that only glibc has, as {name: (file, line)}, and the uses."""
    uses = _uses(program)
    line_of = {}
    for use in uses:
        line_of.setdefault(use.file, use)
    files = {}
    for name in program.c_files:
        path = Path(name)
        use = line_of.get(path)
        read = read_object_file(path)
        if read.problem:
            raise AlankarError(f"'{use.written if use else path.name}' can't be built into a program for Linux: "
                               f"{read.problem}.", at=use.line if use else None, fix=ZIG_FIX)
        files[path] = read
    for use in uses:
        has = files[use.file].defined
        if use.function in has:
            continue
        mangled = [n for n in has if n.startswith("_Z") and f"{len(use.function)}{use.function}" in n]
        functions = sorted(n for n in has if not n.startswith((".", "_")))
        raise AlankarError(
            f"'{use.written}' has no function '{use.function}'.", at=use.line,
            why=(f"It was compiled as C++, so its name was changed ({mangled[0]})." if mangled else
                 f"The functions it has are: {_short(functions)}." if functions else "It has no functions at all."),
            fix=("Put extern \"C\" before the function in its C++ file, so it keeps its name." if mangled else
                 "Check the name (C's names are case-sensitive), and that the function isn't 'static' in its C file."))
    # what is linked in: every .o, and each member of a .a that has something wanted (as the linker does)
    wanted = {use.function: use for use in uses}
    defined: set = set()
    needed: dict = {}  # name -> the file that calls it
    for path, read in files.items():
        if not read.archive:
            defined |= read.defined
            for name in read.parts[0].undefined:
                needed.setdefault(name, path)
    for name, use in wanted.items():
        needed.setdefault(name, use.file)
    pulled: set = set()
    grew = True
    while grew:
        grew = False
        for path, read in files.items():
            if not read.archive:
                continue
            for i, part in enumerate(read.parts):
                if (path, i) in pulled or not any(n in part.defined and n not in defined for n in needed):
                    continue
                pulled.add((path, i))
                defined |= part.defined
                for name in part.undefined:
                    needed.setdefault(name, path)
                grew = True
    missing = {name: path for name, path in needed.items()
               if name not in defined and name not in musl_symbols() and name not in LINKER_MADE}
    return missing, uses, line_of


def needs_glibc(program) -> str:
    """Why the program must be linked with glibc (for needs, in alankar/compiler.py), or "" if musl will do; a
    plain mistake if a C function's file can't be used."""
    if not program.c_files:
        return ""
    missing, _, line_of = _resolve(program)
    if not missing:
        return ""
    glibc = glibc_symbols()
    on_linux = sys.platform.startswith("linux")
    if on_linux:
        nowhere = {n: p for n, p in missing.items() if n not in glibc and not n.startswith("__")}
        if nowhere:
            path = next(iter(nowhere.values()))
            use = line_of.get(path)
            raise AlankarError(
                f"'{use.written if use else path.name}' uses {_short(n for n, p in nowhere.items() if p == path)}, "
                f"which isn't in it, in the other C files this program names, or in the C library.",
                at=use.line if use else None,
                why="A C function's file is built into the program with nothing but the C library, so whatever it "
                    "calls must be in it, or in another .o or .a file this program uses a C function from.",
                fix="Put what it needs into the same .a file (python -m ziglang ar rcs mine.a one.o two.o).")
        only_glibc = {n: p for n, p in missing.items() if n in glibc}
        if not only_glibc:
            return ""  # (the compiler's own helpers, such as __udivti3: Zig has them)
        path = next(iter(only_glibc.values()))
        return f"C functions from {path.name} (it uses {_short(n for n, p in only_glibc.items() if p == path)})"
    likely = {n: p for n, p in missing.items()
              if not n.startswith("__") or n.endswith("_chk") or n.startswith(("__isoc23_", "__libc_"))}
    if not likely:
        return ""
    path = next(iter(likely.values()))
    use = line_of.get(path)
    names = _short(n for n, p in likely.items() if p == path)
    raise AlankarError(
        f"'{use.written if use else path.name}' uses {names}, which the C library programs for Linux are built with "
        f"from Windows (musl, built in) doesn't have.", at=use.line if use else None,
        why="If it is Linux's own C library's (glibc's), the program has to be linked with glibc, which can be done "
            "only on Linux.",
        fix=("Build this program on Linux (or in WSL), where it is linked with glibc; or build the C file for musl: "
             "python -m ziglang cc -target x86_64-linux-musl -O2 -c maths.c -o maths.o."))


def notes(program) -> list[AlankarError]:
    """A note on the line of a C function whose file makes the program a glibc one (see the top of this file)."""
    if not program.c_files or not sys.platform.startswith("linux"):
        return []
    missing, _, line_of = _resolve(program)
    only_glibc = {n: p for n, p in missing.items() if n in glibc_symbols()}
    if not only_glibc:
        return []
    path = next(iter(only_glibc.values()))
    use = line_of.get(path)
    from . import glibc_version
    note = AlankarError(
        f"'{use.written if use else path.name}' uses {_short(n for n, p in only_glibc.items() if p == path)}, which "
        f"only Linux's own C library (glibc) has, so this program is linked with glibc, dynamically.",
        at=use.line if use else None,
        why=f"It runs on Linux computers with glibc {glibc_version()} or newer, rather than being one file that runs on "
            f"any Linux.",
        fix="To make it one file again, build the C file for musl: python -m ziglang cc -target x86_64-linux-musl "
            "-O2 -c maths.c -o maths.o.", warning=True)
    note.note = True
    return [note]

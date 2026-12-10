"""Linux's own libraries, loaded when a program first needs one: no -dev packages and no pkg-config to build it.

system_libraries.toml lists, for each library a bridge uses (GTK 4, PulseAudio, CUPS, ICU, ...), its names, the
Ubuntu (Debian) packages that bring it, what a program uses it for, and every function the bridges call in it
('python -m alankar.tools.linux_libraries' writes the functions from the bridges, on the computer that makes
releases). A program is linked, instead of with the libraries, with lazy_objects(): a trampoline for each of their
functions its objects call (read from the objects themselves: undefined_functions), and lazy_libraries.c, which
loads a library the first time one of its functions is called, or says what is missing and offers to install it
(asking first). A table in the program (its .alankar_lazy section) names those functions and libraries, for
'alankar outline' (alankar/understand/elf.py)."""

from __future__ import annotations

import hashlib
import os
import struct
import subprocess
import tempfile
import tomllib
from functools import cache
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
TABLE = HERE / "system_libraries.toml"
LOADER = HERE / "lazy_libraries.c"
SECTION = ".alankar_lazy"   # (entries of four pointers: the function's name, its trampoline, its slot, its library)


@cache
def libraries() -> list[dict]:
    with open(TABLE, "rb") as f:
        return tomllib.load(f)["library"]


def functions(table: list[dict] | None = None) -> dict[str, str]:
    """Every function the bridges call in Linux's own libraries: name -> its library's key."""
    return {name: library["key"] for library in (table or libraries()) for name in library["functions"]}


# --- which functions a program's objects call: read from them (a computer may have no nm) -------------------------

def _object_symbols(data: bytes) -> tuple[set[str], set[str]]:
    """The global names a 64-bit ELF object (.o) leaves undefined (for the linker to find elsewhere), and those it
    defines."""
    undefined, defined = set(), set()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return undefined, defined
    sh_at = struct.unpack_from("<Q", data, 40)[0]
    sh_size, sh_count = struct.unpack_from("<HH", data, 58)
    headers = [struct.unpack_from("<IIQQQQIIQQ", data, sh_at + i * sh_size) for i in range(sh_count)]
    for _, kind, _, _, offset, size, link, _, _, entry in headers:
        if kind != 2 or not entry:   # SHT_SYMTAB
            continue
        names_at = headers[link][4]
        for k in range(size // entry):
            name, info, _, shndx, _, _ = struct.unpack_from("<IBBHQQ", data, offset + k * entry)
            if name and info >> 4 in (1, 2):   # (global or weak)
                text = data[names_at + name:data.index(b"\0", names_at + name)].decode("ascii", "replace")
                (undefined if shndx == 0 else defined).add(text)
    return undefined, defined


def _archive_members(data: bytes):
    """The objects in a static library (.a, the ar format)."""
    at = 8
    while at + 60 <= len(data):
        name, size = data[at:at + 16].rstrip(), int(data[at + 48:at + 58].decode().strip() or 0)
        if name not in (b"/", b"//", b"/SYM64/"):
            yield data[at + 60:at + 60 + size]
        at += 60 + size + (size & 1)


def undefined_functions(paths) -> set[str]:
    """The names these objects and static libraries call but don't define (one's call to another's is left out)."""
    wanted, defined = set(), set()
    for path in paths:
        path = Path(path)
        if path.suffix not in (".o", ".a") or not path.is_file():
            continue
        data = path.read_bytes()
        for piece in (_archive_members(data) if data[:8] == b"!<arch>\n" else [data]):
            undefined, defines = _object_symbols(piece)
            wanted |= undefined
            defined |= defines
    return wanted - defined


# --- the trampolines ------------------------------------------------------------------------------------------------

def _c_text(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def lazy_source(wanted=None, table: list[dict] | None = None) -> str:
    """The C for the trampolines of these functions (all the table's, if None) and their tables; lazy_libraries.c
    is compiled beside it. For system_libraries.toml, or another table (tests/test_linux.py: a library no computer
    has)."""
    table = table or libraries()
    every = functions(table)
    names = sorted(name for name in every if wanted is None or name in wanted)
    used = [library for library in table if any(every[name] == library["key"] for name in names)]
    index = {library["key"]: number for number, library in enumerate(used)}
    lines = ["/* Made by alankar/bridges/linux/lazy.py from system_libraries.toml: don't change it by hand. */",
             "struct alk_library { const char *what; const char *names; const char *packages; int versioned; };",
             "const struct alk_library alk_libraries[] = {"]
    for library in used:
        lines.append(f"    {{{_c_text(library['what'])}, {_c_text('|'.join(library['names']))}, "
                     f"{_c_text('|'.join(library['packages']))}, {1 if library.get('versioned') else 0}}},")
    lines += ["};", f"const int alk_library_count = {len(used)};",
              "const char *const alk_function_names[] = {"]
    lines += [f"    {_c_text(name)}," for name in names]
    lines += ["};", "const int alk_function_library[] = {"]
    lines += [f"    {index[every[name]]}," for name in names]
    lines += ["};", f"void *alk_function_addresses[{len(names)}];", ""]
    # for 'alankar outline': each function's name, trampoline, slot and library (the first of its names)
    lines += [f"extern char {name}[];" for name in names]
    lines += ["struct alk_lazy_name { const char *name; const void *trampoline; void **slot; const char *library; };",
              f'__attribute__((used, section("{SECTION}"), aligned(32)))',
              f"static struct alk_lazy_name alk_lazy_names[{len(names)}] = {{"]
    for number, name in enumerate(names):
        library = used[index[every[name]]]
        lines.append(f"    {{{_c_text(name)}, {name}, &alk_function_addresses[{number}], "
                     f"{_c_text(library['names'][0].replace('%d', 'N'))}}},")
    lines += ["};", "", "__asm__(", '    ".text\\n"']
    for number, name in enumerate(names):
        # (hidden: never exported, so a library being loaded can't bind to the trampoline instead of its own)
        lines += [f'    ".globl {name}\\n.hidden {name}\\n.type {name},@function\\n{name}:\\n"',
                  f'    "    movq alk_function_addresses+{8 * number}(%rip), %r11\\n"',
                  '    "    testq %r11, %r11\\n    jz 1f\\n    jmpq *%r11\\n"',
                  f'    "1:  movq ${number}, %r11\\n    jmp alk_lazy_common\\n.size {name}, .-{name}\\n"']
    lines.append(");")
    return "\n".join(lines) + "\n"


def lazy_objects(inputs, table: list[dict] | None = None) -> list[Path]:
    """What a program linked from these objects and static libraries (inputs) is linked with instead of Linux's own
    libraries: the trampolines of the functions it calls in them, and the loader, compiled for glibc once for each
    such set (kept in Alankar's cache). None, if it calls none."""
    from ..build import cache_folder
    from . import BRIDGE_GLIBC, zig
    wanted = undefined_functions(inputs) & set(functions(table))
    if not wanted:
        return []
    text = lazy_source(wanted, table)
    target = f"x86_64-linux-gnu.{BRIDGE_GLIBC}"
    fingerprint = hashlib.sha256((text + "\1" + LOADER.read_text(encoding="utf-8") + "\1" + target).encode())
    folder = cache_folder() / "linux-lazy" / fingerprint.hexdigest()[:16]
    made = [folder / "lazy_functions.o", folder / "lazy_libraries.o"]
    if all(piece.exists() for piece in made):
        return made
    folder.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="lazy.building-", dir=folder.parent))
    try:
        (work / "lazy_functions.c").write_text(text, encoding="utf-8")
        for source in (work / "lazy_functions.c", LOADER):
            # (-fno-builtin: the trampolines' names are declared as what they are here, not as the C library's
            # functions clang knows, such as pow)
            done = subprocess.run([*zig(), "cc", "-target", target, "-O2", "-fno-sanitize=all", "-fno-builtin", "-c",
                                   str(source), "-o", str(work / (source.stem + ".o"))], capture_output=True,
                                  text=True)
            if done.returncode != 0:
                raise BuildError(f"Zig's compiler couldn't build {source.name} for Linux:\n"
                                 f"{done.stdout}{done.stderr}".strip())
        (work / "lazy_functions.c").unlink()
        if folder.exists():
            return made
        os.replace(work, folder)
    finally:
        if work.exists():
            for piece in work.iterdir():
                piece.unlink()
            work.rmdir()
    return made

"""A program's machine instructions, read with Microsoft's own disassembler (dumpbin /disasm, from the Build Tools
Alankar already needs), and the functions they make up.

A function's start and end come from the program's exception table (.pdata: every 64-bit Windows function that
calls another, or uses the stack, is listed there, so Windows can unwind it), and functions too small to be listed
are found by the calls made to them. Each function is then given what can be known about it without its source:
the Windows functions it reaches (directly, or through the functions it calls), the text it uses, and whether it is
the program's own code, the code Alankar added, or the C runtime's.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from ..errors import AlankarError, BuildError
from .program import Program

_LINE = re.compile(r"^\s+([0-9A-F]{16}): (\S+)(?:\s+(.*))?$")
_ADDRESS = re.compile(r"\b([0-9A-F]{16})h?\b")
_MEMORY = re.compile(r"\[([0-9A-F]{16})h\]")
_IMMEDIATE_STORE = re.compile(r"^(byte|word|dword|qword) ptr \[(\w+)(?:([+-])([0-9A-F]+)h)?\],([0-9A-F]+)h?$")
JUMPS = {"jmp", "je", "jne", "jz", "jnz", "jl", "jle", "jg", "jge", "jb", "jbe", "ja", "jae", "js", "jns", "jo",
         "jno", "jp", "jnp", "jc", "jnc", "jrcxz", "jecxz"}


@dataclass
class Instruction:
    address: int
    mnemonic: str
    operands: str
    target: int | None = None        # a call's or jump's destination (written as an address)
    memory: int | None = None        # an address it reads or writes ([0000000140019380h])

    def __str__(self) -> str:
        return f"{self.mnemonic:<11} {self.operands}".rstrip()


@dataclass
class Function:
    start: int
    end: int
    instructions: list[Instruction] = field(default_factory=list)
    calls: list[int] = field(default_factory=list)          # the functions it calls, in order (with repeats)
    tail_jumps: set[int] = field(default_factory=set)       # functions it jumps to at its end (a tail call)
    imports: set[str] = field(default_factory=set)          # the Windows functions it calls itself
    reaches: set[str] = field(default_factory=set)          # ... and through every function it calls
    texts: list[tuple[int, str]] = field(default_factory=list)   # (where it is used, the text) in order
    name: str = ""                                          # what it is known as ("" when nothing is known)
    part: str = "code"   # 'program' (the program's own), 'thunk' (a jump to a Windows function), 'runtime', 'code'

    @property
    def size(self) -> int:
        return self.end - self.start


@cache
def dumpbin() -> Path:
    from ..backend.msvc_linker import find_msvc
    tool = find_msvc().link_exe.parent / "dumpbin.exe"
    if not tool.exists():
        raise BuildError(f"Microsoft's disassembler isn't where the linker is ({tool}). It comes with 'Visual Studio "
                         f"Build Tools' ('Desktop development with C++'); run 'alankar doctor'.")
    return tool


def instructions(program: Program) -> list[Instruction]:
    """Every instruction in the program's code, in order."""
    done = subprocess.run([str(dumpbin()), "/nologo", "/disasm:nobytes", str(program.path)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AlankarError(f"Microsoft's disassembler couldn't read {program.path.name}: "
                           f"{(done.stdout + done.stderr).strip()[:300]}")
    found = []
    for line in done.stdout.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        address, mnemonic, operands = int(m.group(1), 16), m.group(2), (m.group(3) or "").strip()
        operands = re.sub(r"\s+", " ", operands)
        made = Instruction(address, mnemonic, operands)
        if (mnemonic == "call" or mnemonic in JUMPS) and (t := _ADDRESS.fullmatch(operands)):
            made.target = int(t.group(1), 16)
        if m2 := _MEMORY.search(operands):
            made.memory = int(m2.group(1), 16)
        found.append(made)
    return found


@dataclass
class Analysis:
    program: Program
    functions: list[Function]
    by_start: dict[int, Function]
    main: Function | None          # the program's own steps, when it is known (an Alankar program's)
    entry: Function | None

    def function_at(self, address: int) -> Function | None:
        lo, hi = 0, len(self.functions) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            f = self.functions[mid]
            if address < f.start:
                hi = mid - 1
            elif address >= f.end:
                lo = mid + 1
            else:
                return f
        return None

    def label(self, address: int) -> str:
        """A name for an address: the function's name (and how far into it), or the address itself."""
        f = self.function_at(address)
        if f is None:
            return f"0x{address:X}"
        name = f.name or f"function at 0x{f.start:X}"
        return name if address == f.start else f"{name} + 0x{address - f.start:X}"


def analyse(program: Program) -> Analysis:
    code = program.code
    every = [i for i in instructions(program) if code.address <= i.address < code.address + code.size]
    # where functions start: .pdata's, the entry point, exports, and every place something calls
    starts = {start for start, _ in program.function_ranges}
    ends = dict(program.function_ranges)
    starts.add(program.entry)
    starts |= set(program.exports)
    starts |= {i.target for i in every if i.mnemonic == "call" and i.target is not None
               and code.address <= i.target < code.address + code.size}
    ordered = sorted(starts)
    functions: list[Function] = []
    for k, start in enumerate(ordered):
        following = ordered[k + 1] if k + 1 < len(ordered) else code.address + code.size
        end = ends.get(start)
        if end is None or end > following:
            end = following
        functions.append(Function(start, end))
    by_start = {f.start: f for f in functions}
    analysis = Analysis(program, functions, by_start, None, by_start.get(program.entry))
    for i in every:
        f = analysis.function_at(i.address)
        if f is not None:
            f.instructions.append(i)

    # what each function calls, which Windows functions, and which text it uses
    thunks: dict[int, str] = {}
    for f in functions:
        if len(f.instructions) == 1 and f.instructions[0].mnemonic == "jmp" and f.instructions[0].memory in \
                program.imports:
            imported = program.imports[f.instructions[0].memory]
            thunks[f.start] = imported.name
            f.name, f.part = f"{imported.name} (in {imported.library})", "thunk"
    for f in functions:
        if f.part == "thunk":
            continue
        for i in f.instructions:
            if i.mnemonic in ("call", "jmp") and i.memory in program.imports:
                f.imports.add(program.imports[i.memory].name)
            elif i.mnemonic == "call" and i.target is not None:
                if i.target in thunks:
                    f.imports.add(thunks[i.target])
                f.calls.append(i.target)
            elif i.mnemonic == "jmp" and i.target in thunks:  # (a tail call to Windows)
                f.imports.add(thunks[i.target])
            elif i.mnemonic == "jmp" and i.target is not None and i.target in by_start and \
                    not f.start <= i.target < f.end:
                f.tail_jumps.add(i.target)  # (a tail call to another function)
            if i.memory is not None and i.mnemonic in ("lea", "mov") and (text := program.text_at(i.memory)):
                f.texts.append((i.address, text))
    _reach(analysis)
    _name(analysis)
    return analysis


def _reach(analysis: Analysis) -> None:
    """Each function's Windows functions, through every function it calls (until nothing more is learned)."""
    for f in analysis.functions:
        f.reaches = set(f.imports)
    changed = True
    while changed:
        changed = False
        for f in analysis.functions:
            before = len(f.reaches)
            for target in (*f.calls, *f.tail_jumps):
                callee = analysis.by_start.get(target)
                if callee is not None and callee is not f:
                    f.reaches |= callee.reaches
            if len(f.reaches) != before:
                changed = True


def _name(analysis: Analysis) -> None:
    program = analysis.program
    for address, name in program.exports.items():
        if (f := analysis.by_start.get(address)) is not None:
            f.name = name
    if analysis.entry is not None:
        analysis.entry.name = "start (where Windows starts the program: the C runtime's)"
    code_start = program.code.address
    first = analysis.by_start.get(code_start)
    if program.made_by_alankar and first is not None and first.part != "thunk":
        # Alankar puts the program's own steps first: its object file is the linker's first, and main comes first
        # in it. (Checked: it must also be reached from the start.)
        if _reached_from(analysis, analysis.entry, first.start):
            analysis.main = first
            first.name = "main (the program's own steps)"
    # The program's own code (Alankar's: the program, its taught sentences and the helpers Alankar adds) comes
    # before the libraries' (the linker puts the program's object file first): everything below the lowest function
    # the start reaches without going through main.
    if analysis.main is not None:
        library = _reachable(analysis, analysis.entry, avoid=analysis.main.start)
        low = min((s for s in library if s > analysis.main.start), default=program.code.address + program.code.size)
        for f in analysis.functions:
            if f.part == "code":
                f.part = "program" if f.start < low else "runtime"
    else:
        for f in analysis.functions:
            if f.part == "code":
                f.part = "runtime" if f is analysis.entry else "code"


def _reachable(analysis: Analysis, start: Function | None, avoid: int | None = None) -> set[int]:
    seen: set[int] = set()
    todo = [start.start] if start is not None else []
    while todo:
        at = todo.pop()
        if at in seen or at == avoid:
            continue
        seen.add(at)
        f = analysis.by_start.get(at)
        if f is not None:
            todo.extend(f.calls)
            todo.extend(i.target for i in f.instructions if i.mnemonic == "jmp" and i.target is not None
                        and analysis.by_start.get(i.target) is not None)
    return seen


def _reached_from(analysis: Analysis, start: Function | None, wanted: int) -> bool:
    return wanted in _reachable(analysis, start)


def built_texts(f: Function, upto: int | None = None, after: int | None = None) -> list[str]:
    """Short text the compiler wrote straight into memory, a few bytes at a time ('mov dword ptr [rcx+10h],
    6C6C6548h' then 'mov dword ptr [rcx+13h],202C6F6Ch' is "Hello, "), between two addresses of a function."""
    stores: dict[str, dict[int, int]] = {}
    for i in f.instructions:
        if (after is not None and i.address <= after) or (upto is not None and i.address >= upto):
            continue
        if i.mnemonic != "mov" or not (m := _IMMEDIATE_STORE.match(i.operands)):
            continue
        width = {"byte": 1, "word": 2, "dword": 4, "qword": 8}[m.group(1)]
        offset = int(m.group(4), 16) if m.group(4) else 0
        offset = -offset if m.group(3) == "-" else offset
        value = int(m.group(5), 16)
        if value.bit_length() > width * 8:
            continue
        place = stores.setdefault(m.group(2), {})
        for k in range(width):
            place[offset + k] = (value >> (8 * k)) & 0xFF
    found = []
    for place in stores.values():
        run: list[int] = []
        last = None
        for offset in sorted(place):
            if last is not None and offset != last + 1:
                found.append(bytes(run))
                run = []
            run.append(place[offset])
            last = offset
        if run:
            found.append(bytes(run))
    texts = []
    for raw in found:
        raw = raw.rstrip(b"\0")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if len(text) >= 3 and all(32 <= ord(c) < 127 or c in "\n\t" or ord(c) > 159 for c in text) and \
                sum(c.isalpha() for c in text) >= 2:
            texts.append(text)
    return texts

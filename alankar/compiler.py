"""The whole journey of a program, stage by stage, in one place."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .backend import build_module, compile_to_object, link
from .backend.llvm_backend import check_machine_code
from .checker import Checker, NameInfo, check
from .checker.reachable import unreachable_steps
from .errors import AlankarError
from .reader import read_program
from .reader.tree import Program, Teach
from .translator import InstructionList, translate


def read_source(path: Path) -> str:
    return Path(path).read_text(encoding="utf-8-sig")  # -sig: ignore the marker Notepad may add


def check_source(source: str, path: Path | None = None) -> Program:
    """Reader + Checker. Stops at the first mistake. path: where the program is (for the files it uses)."""
    program = check(read_program(source, path=path))
    if "strict" in program.modes:  # strict mode: warnings are mistakes
        for warning in unreachable_steps(program.sentences):
            warning.warning = False
            raise warning
    return program


@dataclass
class Analysis:
    program: Program                 # every sentence that could be read
    problems: list[AlankarError]     # every mistake found, in line order
    names: dict[str, NameInfo]       # every name given a value, and where
    warnings: list[AlankarError]     # likely mistakes that don't stop the build (steps that never run)

    @property
    def taught(self) -> dict[str, Teach]:
        """Every sentence this program teaches, by its words."""
        return {s.name: s for s in self.program.sentences if isinstance(s, Teach)}


def analyse(source: str, path: Path | None = None) -> Analysis:
    """Reader + Checker, finding every mistake instead of stopping at the first.
    This is what editors (through the language server) and `alankar check` use."""
    problems: list[AlankarError] = []
    program = read_program(source, problems=problems, path=path)
    checker = Checker()
    checker.check_program(program, problems=problems)
    warnings = unreachable_steps(program.sentences)
    if "strict" in program.modes:  # strict mode: warnings are mistakes
        for warning in warnings:
            warning.warning = False
        problems, warnings = problems + warnings, []
    problems.sort(key=lambda p: (bool(p.file), p.line or 0, (p.span or (0, 0))[0]))
    return Analysis(program, problems, checker.names, warnings)


def to_instructions(source: str, testing: bool = False, path: Path | None = None) -> InstructionList:
    return translate(check_source(source, path), testing)


@dataclass
class BuildResult:
    exe: Path
    llvm_ir: str  # the optimised IR, for anyone curious what LLVM made of the program
    warnings: list[AlankarError] = field(default_factory=list)


def build(source: str, exe: Path, optimise: int = 2, testing: bool = False, path: Path | None = None,
          debugging: bool = False, target: str = "windows", for_this_computer: bool = False) -> BuildResult:
    """All stages: text -> tree -> checked tree -> instructions -> LLVM -> .obj -> .exe
    testing: for 'alankar test', where the 'test that' sentences run. path: where the program is.
    debugging: for 'alankar debug', where each line may pause (see alankar/runtime/debug.py)."""
    program = check_source(source, path)
    if program.packages is not None:
        program.packages.write_lock()  # the exact package versions it was built with
    instructions = translate(program, testing, debugging, target)
    check_machine_code(instructions)  # (only programs with machine instructions have any to check)
    module = build_module(instructions)
    object_code, optimised_ir = compile_to_object(module, optimise, for_this_computer)
    exe = Path(exe).resolve()
    exe.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="alankar-") as work:
        obj = Path(work) / (exe.stem + ".obj")
        obj.write_bytes(object_code)
        link(obj, exe, program.c_files)
    return BuildResult(exe, optimised_ir, unreachable_steps(program.sentences))

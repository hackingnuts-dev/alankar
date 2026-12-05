"""'if building for windows:' and 'if building for arduino:': steps for one kind of computer only."""

import subprocess

import pytest

from alankar.compiler import build, check_source
from alankar.translator import translate
from alankar.translator.instructions import Constant, ShowValue

PROGRAM = ('if building for arduino:\n    show "board"\notherwise if building for web:\n    show "browser"\n'
           'otherwise:\n    show "computer"\nif not building for windows:\n    show "not windows"\n'
           'show building for windows\n')


def _shown(target):
    instructions = translate(check_source(PROGRAM), target=target).instructions
    return [i.operand.value for i in instructions if isinstance(i, ShowValue) and isinstance(i.operand, Constant)]


def test_only_the_steps_for_the_computer_being_built_for_are_kept():
    assert _shown("windows") == ["computer", True]
    assert _shown("web") == ["browser", "not windows", False]
    assert _shown("arduino") == ["board", "not windows", False]


@pytest.mark.windows_only("it builds a program for Windows and runs it (building for windows is only on Windows)")
def test_a_windows_build_runs_the_windows_steps(tmp_path):
    exe = build(PROGRAM, tmp_path / "program.exe").exe
    assert subprocess.run([str(exe)], capture_output=True).stdout.decode().split() == ["computer", "yes"]

"""Run every example program and every deliberately broken program.

tests/programs/NAME.alk  is built into a real .exe and run; its output must equal NAME.out
                         (if NAME.in exists, it is what the person types)
tests/errors/NAME.alk    must be refused with exactly the message in NAME.err

To add a test, add files; no code changes needed.
"""

from pathlib import Path
import subprocess

import pytest

from alankar.compiler import build, read_source, to_instructions
from alankar.errors import AlankarError

HERE = Path(__file__).parent
PROGRAMS = sorted((HERE / "programs").glob("*.alk"))
BROKEN = sorted((HERE / "errors").glob("*.alk"))


@pytest.mark.parametrize("program", PROGRAMS, ids=lambda p: p.stem)
def test_program_output(program: Path, tmp_path: Path):
    expected = program.with_suffix(".out").read_text(encoding="utf-8")
    typed = program.with_suffix(".in")  # what a person types, for programs that ask
    stdin = typed.read_bytes() if typed.exists() else b""
    exe = build(read_source(program), tmp_path / (program.stem + ".exe")).exe
    run = subprocess.run([str(exe)], input=stdin, capture_output=True, timeout=30, cwd=tmp_path)  # files go there
    assert run.returncode == 0, run.stderr
    assert run.stdout.decode("utf-8").replace("\r\n", "\n") == expected


@pytest.mark.parametrize("program", BROKEN, ids=lambda p: p.stem)
def test_error_message(program: Path):
    expected = program.with_suffix(".err").read_text(encoding="utf-8").strip()
    with pytest.raises(AlankarError) as mistake:  # (checked, then translated: some mistakes are found there)
        to_instructions(read_source(program))
    assert str(mistake.value) == expected


def test_every_example_has_its_expected_file():
    missing = [p.name for p in PROGRAMS if not p.with_suffix(".out").exists()]
    missing += [p.name for p in BROKEN if not p.with_suffix(".err").exists()]
    assert not missing, f"no expected output for: {missing}"

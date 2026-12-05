"""Edge cases for every working parity concept: empty lists, zero, negative numbers, huge numbers, unicode text.

tests/edge/NAME.alk   is built and run; its output must equal NAME.out
                      (NAME.in, if there, is what the person types; NAME.exit, if there, is the exit code the
                      program must stop with: a program that stops on purpose, as with a number too big)
                      (NAME.linux.out and NAME.linux.exit: what it does on Linux instead, where that is different by
                      design, as with exit codes, which Linux keeps to 0-255; NAME.linux.alk: the program itself,
                      on Linux, for one about Windows' own commands)

NAME starts with the parity concept it hardens (06_02_lists_empty.alk hardens 06_02_lists). To add a test, add
files; no code changes needed.
"""

import subprocess
from pathlib import Path

import pytest

from alankar.compiler import build, read_source
from alankar.platforms import WindowsOnlyForNow, reason

HERE = Path(__file__).parent
PROGRAMS = sorted(p for p in (HERE / "edge").glob("*.alk") if not p.name.endswith(".linux.alk"))


@pytest.mark.parametrize("program", PROGRAMS, ids=lambda p: p.stem)
def test_edge_case(program: Path, tmp_path: Path):
    from alankar.tools.parity import expected_file
    expected = expected_file(program, ".out").read_text(encoding="utf-8")
    typed = program.with_suffix(".in")
    stdin = typed.read_bytes() if typed.exists() else b""
    exit_file = expected_file(program, ".exit")
    code = int(exit_file.read_text().strip()) if exit_file.exists() else 0
    source = expected_file(program, ".alk")
    try:
        exe = build(read_source(source), tmp_path / (program.stem + ".exe"), path=source).exe
    except WindowsOnlyForNow as refused:  # (on Linux: a pillar that is Windows only, for now)
        pytest.skip(reason(refused.entry))
    run = subprocess.run([str(exe)], input=stdin, capture_output=True, timeout=60, cwd=tmp_path)
    assert run.returncode == code, run.stderr.decode("utf-8", "replace")
    shown = (run.stdout + (run.stderr if code else b"")).decode("utf-8").replace("\r\n", "\n")
    assert shown == expected


def test_every_working_concept_has_edge_cases():
    from alankar.tools.parity import load_concepts
    working = [c.path.stem for c in load_concepts() if not c.by_design]
    covered = {p.stem for p in PROGRAMS}
    missing = [w for w in working if not any(c.startswith(w) for c in covered)]
    assert not missing, f"no edge cases yet for: {', '.join(missing)}"


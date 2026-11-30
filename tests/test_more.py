"""Behaviour that needs more than an expected-output file (running programs, the test command)."""

import subprocess
from pathlib import Path

from alankar.compiler import analyse, build
from alankar.tools import cli


def run(source: str, tmp_path: Path, typed: str = "") -> subprocess.CompletedProcess:
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], input=typed.encode(), capture_output=True, timeout=30, cwd=tmp_path)


def test_whole_division_by_zero_stops_with_a_message(tmp_path):
    result = run("ask for n\nshow the whole part of 7 divided by n\n", tmp_path, "0\n")
    assert result.returncode == 1
    assert "I can't divide by zero" in result.stderr.decode()

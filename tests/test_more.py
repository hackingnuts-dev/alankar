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


def test_a_missing_key_nothing_handles_stops_with_a_message(tmp_path):
    result = run('prices is a table of "pen" to 15\nshow prices for "pencil"\n', tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == "Line 2: 'show prices for \"pencil\"'. There is no \"pencil\" in prices."


def test_a_slice_outside_the_list_stops_with_a_message(tmp_path):
    result = run("numbers is a list of 10, 20\nshow items 2 to 5 of numbers\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 2: 'show items 2 to 5 of numbers'. Items 2 to 5 aren't all in the list, which has 2 items.")


def test_the_square_root_of_a_negative_number_stops_with_a_message(tmp_path):
    result = run("ask for n\nshow the square root of n\n", tmp_path, "-4\n")
    assert result.returncode == 1
    assert "A negative number (-4) has no square root." in result.stderr.decode()


def test_json_from_alankar_is_valid_json(tmp_path):
    import json
    program = ('members is a list of "Asha", "Ravi"\n'
               'team is a group with name "Bl\u00e9u" and started 15 March 2024 and members members\n'
               'show team as JSON\n'
               'show ("tab" joined with a tab joined with "x" joined with a quote mark) as JSON\n')
    result = run(program, tmp_path)
    first, second = result.stdout.decode("utf-8").splitlines()
    assert json.loads(first)["members"] == ["Asha", "Ravi"]
    assert json.loads(second) == 'tab\tx"'

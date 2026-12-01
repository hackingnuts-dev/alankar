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


TESTED = (
    "to double a number:\n    give back number times 2\n\n"
    'prices is a table of "pen" to 15\n'
    "test that double 21 is 42\n"
    "test that double 2 is 5\n"
    'test that prices for "pencil" is 3\n'
    "test that 3 is in a list of 1, 2, 3\n"
)


def test_alankar_test_runs_the_tests_and_says_which_pass(tmp_path):
    exe = build(TESTED, tmp_path / "tested.exe", testing=True).exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.returncode == 1  # one or more failed
    assert result.stdout.decode().replace("\r\n", "\n") == (
        "passed: Line 5: test that double 21 is 42\n"
        "FAILED: Line 6: test that double 2 is 5 (double 2 is 4)\n"
        'FAILED: Line 7: test that prices for "pencil" is 3 (There is no "pencil" in prices.)\n'
        "passed: Line 8: test that 3 is in a list of 1, 2, 3\n"
        "4 tests: 2 passed, 2 failed.\n")


def test_all_tests_passing_exits_with_0(tmp_path):
    exe = build("test that 1 plus 1 is 2\n", tmp_path / "ok.exe", testing=True).exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.returncode == 0
    assert result.stdout.decode().strip().splitlines()[-1] == "1 test: 1 passed, 0 failed."


def test_the_test_command_exists_and_handles_programs_without_tests(tmp_path, capsys):
    program = tmp_path / "plain.alk"
    program.write_text('show "hi"\n', encoding="utf-8")
    assert cli.main(["test", str(program)]) == 0
    assert "has no 'test that' sentences" in capsys.readouterr().out


def warnings_for(source: str) -> list[str]:
    analysis = analyse(source)
    assert not analysis.problems, analysis.problems
    return [str(w) for w in analysis.warnings]


def test_steps_after_leaving_are_warned_about_once_per_group():
    assert warnings_for(
        "to check a number:\n"
        "    if number is more than 0:\n"
        "        give back \"positive\"\n"
        "    otherwise:\n"
        "        fail with \"too small\"\n"
        "    show \"never\"\n"
        "    show \"never either\"\n"
        "\n"
        "show check 5\n"
        "for each n from 1 to 3:\n"
        "    skip\n"
        "    show n\n") == [
        "Line 6: 'show \"never\"'. This step can never run, because every way through the if on line 2 leaves "
        "first. Remove it or move it above line 2.",
        "Line 12: 'show n'. This step can never run, because 'skip' on line 11 always leaves first. Remove it or "
        "move it above line 11."]


def test_a_forever_loop_without_stop_never_lets_the_next_step_run():
    assert warnings_for("repeat forever:\n    show 1\nshow 2\n") == [
        "Line 3: 'show 2'. This step can never run, because 'repeat forever' on line 1 never ends (nothing inside "
        "it says 'stop'). Remove it or move it above line 1."]
    assert warnings_for("repeat forever:\n    if yes:\n        stop\nshow 2\n") == []
    assert warnings_for("repeat forever:\n    for each n from 1 to 2:\n        stop\nshow 2\n") != []


def test_steps_that_may_run_are_not_warned_about():
    assert warnings_for("if yes:\n    show 1\notherwise:\n    show 2\nshow 3\n") == []
    assert warnings_for("depending on 3:\n    when it is 3:\n        show 1\nshow 2\n") == []


def test_warnings_are_shown_but_the_program_still_builds(tmp_path, capsys):
    program = tmp_path / "warned.alk"
    program.write_text("do this 1 times:\n    stop\n    show 1\nshow \"done\"\n", encoding="utf-8")
    assert cli.main(["check", str(program)]) == 0
    assert "Warning: Line 3: 'show 1'. This step can never run" in capsys.readouterr().err
    result = build(program.read_text(encoding="utf-8"), tmp_path / "warned.exe")
    assert len(result.warnings) == 1


def test_unpacking_items_needs_exactly_that_many(tmp_path):
    result = run("a and b are the items of a list of 1, 2, 3\nshow a\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == ("Line 1: 'a and b are the items of a list of 1, 2, 3'. There are 2 "
                                              "names, so the list must have exactly 2 items, and it doesn't.")


def test_unpacking_parts_needs_an_item_for_each_name_but_the_last(tmp_path):
    result = run("a, b and rest are the parts of a list of 1\nshow a\n", tmp_path)
    assert result.returncode == 1
    assert "There is no item 2 to give 'b': the list has 1 items." in result.stderr.decode()


def test_taking_from_an_empty_list_stops_with_a_message(tmp_path):
    result = run("queue is an empty list\nadd 1 to the end of queue\nshow take the first item from queue\n"
                 "show take the first item from queue\n", tmp_path)
    assert result.returncode == 1
    assert result.stdout.decode().strip() == "1"
    assert result.stderr.decode().strip() == ("Line 4: 'show take the first item from queue'. There is nothing "
                                              "to take: 'queue' is empty.")

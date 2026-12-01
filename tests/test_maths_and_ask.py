"""Maths and Ask behaviour that needs more than an expected-output file."""

import subprocess
from pathlib import Path

from alankar.compiler import analyse, build
from alankar.kinds import Kind


def run(source: str, tmp_path: Path, typed: str = "") -> subprocess.CompletedProcess:
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], input=typed.encode(), capture_output=True, timeout=30)


def test_dividing_by_zero_while_running_stops_with_a_message(tmp_path):
    result = run("ask for n\nshow 1\nshow 10 divided by n\nshow 2\n", tmp_path, "0\n")
    assert result.returncode == 1
    assert result.stdout.decode().replace("\r\n", "\n") == "n? 1\n"
    assert result.stderr.decode().strip() == (
        "Line 3: 'show 10 divided by n'. I can't divide by zero: 'n' is 0 here. Make sure it isn't 0 before dividing.")


def test_remainder_by_zero_while_running_stops_too(tmp_path):
    result = run("x is 0\nshow the remainder of 7 divided by x\n", tmp_path)
    assert result.returncode == 1
    assert "I can't divide by zero" in result.stderr.decode()


def test_running_out_of_answers_stops_instead_of_waiting_forever(tmp_path):
    result = run("ask for a\nshow a\n", tmp_path, "")
    assert result.returncode == 1
    assert "no answer to read" in result.stderr.decode()


def test_answers_in_any_language(tmp_path):
    result = run('ask for name\nshow "नमस्ते, " joined with name\n', tmp_path, "दुनिया\n")
    assert result.stdout.decode("utf-8").replace("\r\n", "\n") == "name? नमस्ते, दुनिया\n"


def kinds(source: str) -> dict[str, Kind]:
    analysis = analyse(source)
    assert not analysis.problems, analysis.problems
    return {name: info.kind for name, info in analysis.names.items()}


def test_an_answer_is_text_unless_maths_is_done_with_it():
    assert kinds("ask for name\nshow name\n") == {"name": Kind.TEXT}
    assert kinds("ask for age\nshow age times 2\n") == {"age": Kind.DECIMAL}
    assert kinds("ask for total\nadd 1 to total\n") == {"total": Kind.DECIMAL}


def test_a_name_ever_given_a_decimal_holds_decimals_from_the_start():
    assert kinds("total is 10\nshow total\ndivide total by 4\n") == {"total": Kind.DECIMAL}
    assert kinds("total is 10\nadd 1 to total\n") == {"total": Kind.WHOLE}


def test_add_a_and_b_remembers_result():
    assert kinds("a is 1\nb is 2\nadd a and b\n")["result"] is Kind.WHOLE


def test_maths_symbol_has_a_quick_fix():
    [problem] = analyse("show 2+3\n").problems
    assert problem.span == (6, 7)
    assert problem.fixes[0].replacement == " plus "


def test_a_negative_whole_power_found_while_running_stops_with_a_message(tmp_path):
    result = run("ask for n\nwhole is 3\nwhole is whole minus 5\nshow 2 to the power of whole\n", tmp_path, "1\n")
    assert result.returncode == 1
    assert "A whole number to a negative power isn't a whole number" in result.stderr.decode()


def test_reading_past_the_end_of_a_list_stops_with_a_message(tmp_path):
    result = run("scores is a list of 70, 85\nask for which\nshow item which of scores\n", tmp_path, "3\n")
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 3: 'show item which of scores'. There is no item 3: the list has 2 items. "
        "Check the length first, with 'the length of'.")


def test_a_taught_sentence_that_ends_without_its_answer_stops_with_a_message(tmp_path):
    result = run("to pick a number:\n    if number is 1:\n        give back 10\n\nshow pick 1\nshow pick 2\n", tmp_path)
    assert result.returncode == 1
    assert result.stdout.decode().replace("\r\n", "\n") == "10\n"
    assert "'pick' (taught on line 1) finished without giving back an answer" in result.stderr.decode()


def test_a_whole_power_too_big_to_hold_stops_instead_of_giving_a_wrong_answer(tmp_path):
    # (2 to the power of 100 written out is worked out while building, as a huge whole number)
    result = run("show 3 to the power of 39\nshow 2.0 to the power of 100\nn is 100\nshow 2 to the power of n\n",
                 tmp_path)
    assert result.returncode == 1
    assert result.stdout.decode().replace("\r\n", "\n") == "4052555153018976267\n1.26765060022823e+30\n"
    assert "The answer is too big for a whole number" in result.stderr.decode()


def test_a_failure_nothing_handles_stops_with_where_and_why(tmp_path):
    result = run('to pay an amount:\n    fail with "Not enough money"\n\nshow "before"\npay 50\nshow "after"\n', tmp_path)
    assert result.returncode == 1
    assert result.stdout.decode().replace("\r\n", "\n") == "before\n"
    assert result.stderr.decode().strip() == "Line 5: 'pay 50'. Not enough money"


def test_make_sure_stops_the_program_when_it_isnt_true(tmp_path):
    result = run("total is 0\nshow total\nmake sure total is more than 0\nshow \"after\"\n", tmp_path)
    assert result.returncode == 1
    assert result.stdout.decode().replace("\r\n", "\n") == "0\n"
    assert result.stderr.decode().strip() == (
        "Line 3: 'make sure total is more than 0'. This isn't true, so the program stopped here.")


def test_a_file_nobody_can_read_stops_with_a_plain_message(tmp_path):
    exe = build("read the file nope.txt\nshow contents\n", tmp_path / "program.exe").exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30, cwd=tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 1: 'read the file nope.txt'. I couldn't read the file nope.txt: it doesn't exist, or can't be opened.")

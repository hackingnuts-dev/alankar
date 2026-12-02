"""Maths and Ask behaviour that needs more than an expected-output file."""

import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build, check_source
from alankar.errors import AlankarError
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
    # a number's kind comes from how it is used: a decimal (plain maths and comparisons accept 5.5), unless the
    # program needs a whole number (counting, item positions, remainder), or uses it with a huge number
    assert kinds("ask for age\nshow age times 2\n") == {"age": Kind.DECIMAL}
    assert kinds("ask for total\nadd 1 to total\n") == {"total": Kind.DECIMAL}
    assert kinds("ask for price\nshow price times 1.5\n") == {"price": Kind.DECIMAL}
    assert kinds("ask for p\nshow p is at least 2\n") == {"p": Kind.DECIMAL}
    assert kinds("ask for x\nshow x times (2 to the power of 100)\n") == {"x": Kind.HUGE}


@pytest.mark.parametrize("use", [
    "do this n times:\n    show 1\n",
    "for each number from 1 to n:\n    show number\n",
    "for each number from n to 10:\n    show number\n",
    "scores is a list of 1, 2, 3\nshow item n of scores\n",
    "scores is a list of 1, 2, 3\nshow items 1 to n of scores\n",
    "show the remainder of n divided by 2\n",
    "show the remainder of 10 divided by n\n",
    "show a random whole number from 1 to n\n",
])
def test_an_answer_is_a_whole_number_only_where_the_program_needs_one(use):
    assert kinds("ask for n\nshow n plus 1\n" + use)["n"] is Kind.WHOLE


def test_an_answer_needed_whole_in_a_taught_sentence(tmp_path):
    source = 'to greet:\n    ask for n\n    do this n times:\n        show "hi"\ngreet\n'
    assert run(source, tmp_path, "1.5\n1\n").stdout.decode().replace("\r\n", "\n") == (
        "n? Please type a whole number, for example 42 (not a decimal like 2.5).\nn? hi\n")


def test_an_answer_needed_whole_and_used_with_decimals_is_still_asked_whole(tmp_path):
    source = "ask for n\ndo this n times:\n    show n times 1.5\n"
    assert kinds(source) == {"n": Kind.WHOLE}
    result = run(source, tmp_path, "2.5\n2\n")
    assert result.stdout.decode().replace("\r\n", "\n") == (
        "n? Please type a whole number, for example 42 (not a decimal like 2.5).\nn? 3\n3\n")


def test_asking_as_a_kind_always_wins():
    assert kinds("ask for age as a decimal\nshow age plus 1\n") == {"age": Kind.DECIMAL}
    assert kinds("ask for n as a whole number\nshow n times 1.5\n") == {"n": Kind.WHOLE}
    assert kinds("ask for a and b as decimals\nshow a plus b\n") == {"a": Kind.DECIMAL, "b": Kind.DECIMAL}
    assert kinds('ask "Price?" and call it p as a whole number\nshow p\n') == {"p": Kind.WHOLE}
    assert kinds("use exact decimals\nask for p as an exact decimal\nshow p\n") == {"p": Kind.DECIMAL}
    with pytest.raises(AlankarError, match="only be asked for as an exact decimal in a program that uses exact"):
        check_source("ask for p as an exact decimal\nshow p\n")


def test_why_an_answer_is_its_kind():
    names = analyse("ask for price\nshow price times 1.5\nask for age\nshow age plus 1\nask for name\n"
                    "show name\nask for n as a whole number\nshow n\nask for times\ndo this times times:\n"
                    "    show 1\n").names
    assert names["price"].why == "only used in plain maths and comparisons, so a decimal such as 5.5 can be typed"
    assert names["age"].why == names["price"].why
    assert names["name"].why == "never used as a number, so it is the text typed"
    assert names["n"].why == "asked for as a whole number on line 7"
    assert names["times"].why == ("needed as a whole number for the number of times on line 10 "
                                  "('do this times times:')")


TYPED = "ask for n\nshow n plus 1\ndo this 1 times:\n    show the remainder of n divided by 10\n"


def test_plain_maths_accepts_a_decimal_and_shows_a_whole_one_without_point_0(tmp_path):
    source = "ask for a and b\nadd a and b\nshow the result\nshow a is more than b\n"
    assert run(source, tmp_path, "4\n5.5\n").stdout.decode().replace("\r\n", "\n") == "a? b? 9.5\nno\n"
    assert run(source, tmp_path, "4\n5\n").stdout.decode().replace("\r\n", "\n") == "a? b? 9\nno\n"


def test_a_whole_number_answer_asks_again_for_decimals_and_numbers_too_big(tmp_path):
    result = run(TYPED, tmp_path, "2.5\nabc\n99999999999999999999\n9223372036854775806\n")
    assert result.stdout.decode().replace("\r\n", "\n") == (
        "n? Please type a whole number, for example 42 (not a decimal like 2.5).\n"
        "n? Please type a whole number, for example 42.\n"
        "n? That number is too big for a whole number: they go up to 9223372036854775807 (and down to "
        "-9223372036854775808). Please type a smaller one.\n"
        "n? 9223372036854775807\n6\n")


def test_a_huge_answer_keeps_every_digit(tmp_path):
    result = run("ask for x\nshow x times (2 to the power of 70)\n", tmp_path, "-123456789012345678901234567890\n")
    assert result.stdout.decode().strip() == "x? " + str(-123456789012345678901234567890 * 2 ** 70)


def test_a_decimal_answer_refuses_a_whole_number_it_cant_keep_exactly(tmp_path):
    source = "ask for price\nshow price times 1.5\n"
    result = run(source, tmp_path, "12345678901234567891\n9007199254740992\n")
    assert result.stdout.decode().replace("\r\n", "\n") == (
        "price? That whole number has too many digits for a decimal to keep exactly (a decimal keeps about 15 "
        "digits, so it would be changed). Please type it with fewer digits.\n"
        "price? 1.35107988821115e+16\n")
    # (2 to the power of 60, though long, is kept exactly, so it is fine)
    assert run(source, tmp_path, "1152921504606846976\n").returncode == 0
    strict = run("use strict mode\n" + source, tmp_path, "12345678901234567891\n")
    assert strict.returncode == 1
    assert "strict mode never lets a number change" in strict.stderr.decode()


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

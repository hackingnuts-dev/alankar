"""bench/scripts/ask_ai_bench.py: its five requests can be answered in Alankar, and its check tells a right answer
from a wrong one. (The benchmark itself needs a model on this computer, so it is run by hand, never here.)"""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "bench" / "scripts" / "ask_ai_bench.py"
spec = importlib.util.spec_from_file_location("ask_ai_bench", SCRIPT)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

# A right program for each request, as a person would write it.
ANSWERS = {
    "sum": 'total is 0\nfor each number from 1 to 100:\n    add number to total\nshow "Total: " joined with total\n',
    "times": 'for each n from 1 to 10:\n    show "7 times " joined with n joined with " is " joined with 7 times n\n',
    "average": 'ask "First mark?" and call it a\nask "Second mark?" and call it b\nask "Third mark?" and call it c\n'
               'show "Average: " joined with (a plus b plus c) divided by 3 with 2 decimal places\n',
    "sorted": 'fruits is a list of "pear", "apple", "mango", "kiwi", "fig"\n'
              'for each fruit in fruits sorted from smallest to largest:\n    show fruit\n',
    "primes": 'to check a number:\n    if number is less than 2:\n        give back no\n'
              '    for each d from 2 to number minus 1:\n        if the remainder of number divided by d is 0:\n'
              '            give back no\n    give back yes\n'
              'for each n from 1 to 29:\n    if check n:\n        show n\n',
}


def test_the_requests_are_fixed_and_named():
    assert [key for key, *_ in bench.REQUESTS] == ["sum", "times", "average", "sorted", "primes"]


@pytest.mark.parametrize("key, request_text, typed, wanted", bench.REQUESTS, ids=[r[0] for r in bench.REQUESTS])
def test_a_right_program_is_counted_right(tmp_path, key, request_text, typed, wanted):
    (tmp_path / "program.alk").write_text(ANSWERS[key], encoding="utf-8")
    result, shown = bench.run(tmp_path, typed, wanted)
    assert result == "right", shown


def test_a_wrong_answer_is_counted_wrong(tmp_path):
    (tmp_path / "program.alk").write_text('show "Total: " joined with 5000\n', encoding="utf-8")
    assert bench.run(tmp_path, "", ("5050",))[0] == "wrong"


@pytest.mark.parametrize("paid", ["claude", "openrouter"])
def test_only_models_on_this_computer_can_be_chosen(monkeypatch, capsys, paid):
    monkeypatch.setattr("sys.argv", ["ask_ai_bench.py", paid, "some-model"])
    with pytest.raises(SystemExit):
        bench.main()
    assert f"invalid choice: '{paid}'" in capsys.readouterr().err

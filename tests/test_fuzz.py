"""Fuzzing (tests/hardening/fuzz.py): broken programs never crash the compiler, and every mistake is in plain
English. The full run is 'python tests/hardening/fuzz.py --cases 20000'; here, a few hundred each time, with a
seed that changes every day."""

import datetime
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "hardening"))
import fuzz  # noqa: E402

from alankar.compiler import analyse, check_source  # noqa: E402
from alankar.errors import AlankarError  # noqa: E402


def test_broken_programs_never_crash_the_compiler():
    seed = int(datetime.date.today().strftime("%Y%m%d"))
    found = fuzz.run(400, seed)
    assert not found, found[0].what + "\n--- the program ---\n" + found[0].source + f"\n(seed {seed})"


def test_a_long_chain_of_plus_is_checked_quickly():
    # each 'plus' used to double the time: 10 took 4 seconds, 500 never finished
    start = time.perf_counter()
    assert analyse("show " + " plus ".join(["1"] * 500) + "\n").problems == []
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("source", ["show " + " plus ".join(["1"] * 3000) + "\n",
                                    "show " + "(" * 2000 + "1" + ")" * 2000 + "\n"])
def test_nesting_too_deep_is_a_plain_mistake(source):
    problems = analyse(source).problems
    assert len(problems) == 1 and "nested too deeply" in problems[0].what
    with pytest.raises(AlankarError, match="nested too deeply"):
        check_source(source)


def test_a_mistake_in_a_sentence_taught_inside_another_is_collected():
    # found by the fuzzer: 'to count above' lost its first line, so 'to big' sits inside 'to scale' and is checked
    # on its own; the mistake there used to escape as an exception instead of being one of the mistakes
    source = """to scale a list with factor 2:
    to stretch a number:
        give back number times factor
    give back apply stretch to each number in list

    give back found
    found is 0
    to big a number:
       give back number is more than limit
minus a person with name "" here
    for each number in list:
        if big number:
            add 1 to found
to count above a list with limit 50:

show scale a list of 1, 2, 3
"""
    problems = analyse(source).problems
    assert problems and all(isinstance(p, AlankarError) for p in problems)
    with pytest.raises(AlankarError):
        check_source(source)


def test_an_explanation_is_never_none():
    assert AlankarError("x", why=None, fix=None).why == ""

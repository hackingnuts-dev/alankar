"""Differential testing (tests/hardening/differential.py): random programs against their Python twins.
The full run is 'python tests/hardening/differential.py --programs 2000'; here, a few each time, with a seed
that changes every day (so, over time, many different programs).

A failure says its seed. To run exactly the same programs again:

    ALANKAR_DIFFERENTIAL_SEED=20261205 python -m pytest tests/test_differential.py
    python tests/hardening/differential.py --programs 150 --seed 20261205
"""

import datetime
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "hardening"))
import differential  # noqa: E402

from alankar.compiler import build  # noqa: E402

PROGRAMS = 150


def todays_seed() -> int:
    """ALANKAR_DIFFERENTIAL_SEED if it is set (to run a failure again), otherwise today's date."""
    given = os.environ.get("ALANKAR_DIFFERENTIAL_SEED")
    return int(given) if given else int(datetime.date.today().strftime("%Y%m%d"))


def test_random_programs_show_what_their_python_twins_show():
    seed = todays_seed()
    print(f"differential seed: {seed}")  # (pytest shows it with the failure)
    checked, found = differential.run(PROGRAMS, seed)
    assert checked > 100, f"only {checked} programs checked (seed {seed})"
    assert not found, (
        f"{len(found)} of {checked} random programs differ from their Python twins (seed {seed}). The first, "
        f"program {found[0].program.prefix}:\n" + "\n".join(found[0].program.alankar) + "\n--- Python ---\n" +
        found[0].expected + "--- Alankar ---\n" + found[0].got +
        f"\n\nTo run exactly these programs again: set ALANKAR_DIFFERENTIAL_SEED={seed} and run "
        f"tests/test_differential.py, or 'python tests/hardening/differential.py --programs {PROGRAMS} --seed {seed}'.")


# The program seed 20261205 made (program p57). Its taught sentences p57f0 and p57f1 are never used, so each one's
# input is a guess: text, unless its steps use it as a number. p57f1 only gives its input to p57f0, which works out
# a remainder with it, so p57f1's was guessed to be text, and p57f0 was then checked with text and refused ("I
# can't do maths with text"). The same happened to an answer the person types, given to a sentence that does maths
# with it ('ask for x' then 'show p57f0 x').
SEED_20261205_P57 = """use strict mode
to p57f0 a number:
    give back (the remainder of number divided by 2)

to p57f1 a number:
    give back (p57f0 number)

to p57sum a number:
    if number is at most 0 or number is more than 50:
        give back 0
    give back number plus (p57sum (number minus 1))

p57v1 is (((2.5 plus 18) times (10.0 minus 4)) is ((17 to the power of 1) divided by 8))
p57v2 is ((((minus 19) divided by 2) with 1 decimal places) is (("Dog" in capitals) joined with (1.25 times 14)))
if (0.2 is less than (minus 2)):
    p57v3 is "x"
show (((the remainder of (minus 14) divided by 3) times 20) times ((0.2 rounded) times 12))
if (not (20 is at least ((minus 12) to the power of 2))):
    show the length of "नमस्ते"
    p57v4 is (the remainder of ((the remainder of 5 divided by 1) plus 8) divided by (minus 3))
    show 0.001
otherwise:
    show the length of ("cat" joined with 4)
    show the length of "x"
    p57v5 is ((("x" joined with no) joined with ((minus 0.5) plus (minus 10.0))) joined with (("Ünï" is "Ünï") and no))
show ((2 minus ((minus 15) to the power of 1)) is (minus 5))
p57v6 is (no and yes)
for each p57v7 from minus 1 to minus 2:
    show ((the remainder of (minus 4) divided by 2) minus (the remainder of (minus 14) divided by 1))
    show the length of ("" joined with (10.0 plus ((minus 6) divided by 5)))
    p57v8 is (0.001 plus 0.2)
"""


def test_an_unused_sentence_giving_its_input_to_one_that_does_maths(tmp_path):
    assert "\n".join(differential.make(20261205, 57).alankar) + "\n" == SEED_20261205_P57.removeprefix(
        "use strict mode\n")  # (the generator still makes this program from that seed)
    exe = build(SEED_20261205_P57, tmp_path / "p57.exe").exe
    shown = subprocess.run([str(exe)], capture_output=True, timeout=30).stdout.decode().replace("\r\n", "\n")
    assert shown == "0\n6\n0.001\nno\n"  # (what its Python twin shows)
    assert shown == differential.python_output(differential.make(20261205, 57))


@pytest.mark.parametrize("program, typed, shown", [
    ("to half a number:\n    give back (the remainder of number divided by 2)\nask for x\nshow half x\n", "7", "1"),
    ("to half a number:\n    give back (the remainder of number divided by 2)\nto again a number:\n"
     "    give back (half number)\nask for x\nshow again x\n", "7", "1"),
    ("to scale a number with factor 2:\n    give back number times factor\nask for x\nshow scale 3 with factor x\n",
     "7", "21"),
    ("to big a number:\n    give back number is more than 10\nask for x\nshow big x\n", "12", "yes"),
    ('to greet a name:\n    give back "Hi " joined with name\nask for x\nshow greet x\n', "Asha", "Hi Asha"),
])
def test_an_answer_given_to_a_sentence_that_does_maths_with_it_is_a_number(tmp_path, program, typed, shown):
    exe = build(program, tmp_path / "answer.exe").exe
    done = subprocess.run([str(exe)], input=(typed + "\n").encode(), capture_output=True, timeout=30)
    assert done.stdout.decode().replace("\r\n", "\n") == f"x? {shown}\n", done.stderr


def test_minus_zero_is_shown_as_zero(tmp_path):
    source = ('x is 0.0 times (minus 1)\nshow x\nshow "x=" joined with x\nshow x with 2 decimal places\n'
              'show (minus 0.001) with 2 decimal places\nshow (minus 0.5) with 0 decimal places\n'
              'show a list of x, 1.5\nshow minus 2.5\nshow (minus 0.6) with 0 decimal places\n')
    exe = build(source, tmp_path / "p.exe").exe
    shown = subprocess.run([str(exe)], capture_output=True).stdout.decode().splitlines()
    assert shown == ["0", "x=0", "0.00", "0.00", "-1", "0, 1.5", "-2.5", "-1"]  # (halves away from 0)

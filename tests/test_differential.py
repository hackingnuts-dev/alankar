"""Differential testing (tests/hardening/differential.py): random programs against their Python twins.
The full run is 'python tests/hardening/differential.py --programs 2000'; here, a few each time, with a seed
that changes every day (so, over time, many different programs)."""

import datetime
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "hardening"))
import differential  # noqa: E402

from alankar.compiler import build  # noqa: E402


def test_random_programs_show_what_their_python_twins_show():
    seed = int(datetime.date.today().strftime("%Y%m%d"))
    checked, found = differential.run(150, seed)
    assert checked > 100
    assert not found, ("\n".join(found[0].program.alankar) + "\n--- Python ---\n" + found[0].expected +
                       "--- Alankar ---\n" + found[0].got + f"\n(seed {seed})")


def test_minus_zero_is_shown_as_zero(tmp_path):
    source = ('x is 0.0 times (minus 1)\nshow x\nshow "x=" joined with x\nshow x with 2 decimal places\n'
              'show (minus 0.001) with 2 decimal places\nshow (minus 0.5) with 0 decimal places\n'
              'show a list of x, 1.5\nshow minus 2.5\nshow (minus 0.6) with 0 decimal places\n')
    exe = build(source, tmp_path / "p.exe").exe
    shown = subprocess.run([str(exe)], capture_output=True).stdout.decode().splitlines()
    assert shown == ["0", "x=0", "0.00", "0.00", "-1", "0, 1.5", "-2.5", "-1"]  # (halves away from 0)

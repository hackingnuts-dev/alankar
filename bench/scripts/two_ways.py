"""A whole program from bench/ built with Zig and with Microsoft's tools (the speed tests' settings), each run in
turn, timed start to finish, fastest of RUNS; and whether both printed the same. For the pillars without time_kinds
(science: passes, design) and the core tasks (sort_numbers, multiply_matrices, find_primes, simulate_planets,
process_text, read_write_files).

    python bench/scripts/two_ways.py NAME [RUNS]
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

from common import BENCH, out, pct, run_python

name = sys.argv[1]
runs = int(sys.argv[2]) if len(sys.argv) > 2 else 20
source = BENCH / f"{name}.alk"
work = out(f"two-ways-{name}")
for data in (BENCH / "visual.tle",):   # (what science's program reads)
    shutil.copy(data, work)
exes = {}
for chain in ("zig", "msvc"):
    exe = work / f"{name}_{chain}.exe"
    run_python("from alankar.compiler import build, read_source; from pathlib import Path\n"
               "from alankar.tools.bench import speed_test_about\n"
               f"build(read_source(Path(r'{source}')), Path(r'{exe}'), optimise=3, path=Path(r'{source}'),"
               " for_this_computer=True, about=speed_test_about())\n", chain)
    exes[chain] = exe
best = {chain: float("inf") for chain in exes}
printed = {}
for _ in range(runs):
    for chain, exe in exes.items():
        start = time.perf_counter()
        done = subprocess.run([str(exe)], cwd=work, capture_output=True, stdin=subprocess.DEVNULL, timeout=600)
        best[chain] = min(best[chain], time.perf_counter() - start)
        printed[chain] = done.stdout
answers = "identical output" if printed["zig"] == printed["msvc"] else "DIFFERENT output"
print(f"| {name} | whole program (best of {runs}) | {best['zig']:.3f} s | {best['msvc']:.3f} s | "
      f"{pct(best['zig'], best['msvc'])} | {answers} |")

"""The 3% check before a release: bench's six core tasks, built by master's Alankar (from a master worktree, with
its own toolchain) and by the release's own Python, then timed alternately on this computer; the fastest run counts.

    python release_vs_master.py MASTER_WORKTREE RELEASE_FOLDER OUT_FOLDER [RUNS] [TASK ...]

Prints, for each task, the fastest time of each and release / master. Both programs must print the same thing.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

TASKS = ["sort_numbers", "multiply_matrices", "find_primes", "simulate_planets", "process_text", "read_write_files"]
BUILD = ("import sys; from pathlib import Path; import alankar; print('alankar from', Path(alankar.__file__).parent); "
         "from alankar.compiler import build, read_source; s = Path(sys.argv[1]); "
         "build(read_source(s), Path(sys.argv[2]), optimise=3, path=s, for_this_computer=True)")


def build(kind: str, master: Path, release: Path, source: Path, exe: Path) -> str:
    if kind == "master":   # (the dev venv's Python, with master's source first on the path)
        words = [sys.executable, "-c", BUILD, str(source), str(exe)]
        env = {**__import__("os").environ, "PYTHONPATH": str(master)}
        cwd = master
    else:                  # (the release's own Python, isolated: nothing from this computer's Pythons)
        words = [str(release / "python" / "python.exe"), "-I", "-c", BUILD, str(source), str(exe)]
        env, cwd = None, exe.parent
    done = subprocess.run(words, capture_output=True, text=True, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                          timeout=1800)
    if done.returncode != 0 or not exe.exists():
        raise SystemExit(f"{kind} couldn't build {source.name}: {done.stdout[-800:]} {done.stderr[-800:]}")
    return done.stdout.strip().splitlines()[0]


def run_once(exe: Path, work: Path) -> tuple[float, str]:
    started = time.perf_counter()
    done = subprocess.run([str(exe)], capture_output=True, cwd=work, stdin=subprocess.DEVNULL, timeout=600)
    took = time.perf_counter() - started
    if done.returncode != 0:
        raise SystemExit(f"{exe.name} stopped with code {done.returncode}")
    return took, done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def main() -> int:
    master, release, out = (Path(a).resolve() for a in sys.argv[1:4])
    runs = int(sys.argv[4]) if len(sys.argv) > 4 else 10
    tasks = sys.argv[5:] or TASKS
    bench = Path(__file__).resolve().parents[2]
    out.mkdir(parents=True, exist_ok=True)
    print(f"the fastest of {runs} runs each, alternating master and release")
    for name in tasks:
        exes = {}
        for kind in ("master", "release"):
            folder = out / kind
            folder.mkdir(exist_ok=True)
            exes[kind] = folder / f"{name}.exe"
            where = build(kind, master, release, bench / f"{name}.alk", exes[kind])
            print(f"  {name} ({kind}) built: {where}")
        best = {"master": float("inf"), "release": float("inf")}
        printed = {}
        for round_ in range(runs):
            for kind in (("master", "release") if round_ % 2 == 0 else ("release", "master")):
                took, printed[kind] = run_once(exes[kind], exes[kind].parent)
                best[kind] = min(best[kind], took)
        same = "same output" if printed["master"] == printed["release"] else "OUTPUT DIFFERS"
        ratio = best["release"] / best["master"]
        print(f"{name}: master {best['master']:.4f} s, release {best['release']:.4f} s, release/master {ratio:.3f} "
              f"({(ratio - 1) * 100:+.1f}%), {same}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

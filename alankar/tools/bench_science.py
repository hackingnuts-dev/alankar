"""`alankar bench --science`: the science pillar's speed test. Every pass over Greenwich, in the week after their
elements, of the 155 satellites in bench/visual.tle (Celestrak's "visual" group, fetched on 2 December 2026),
written in Alankar (bench/passes.alk) and in C++ (bench/passes.cpp), which calls the same SGP4 and pass search
(alankar/bridges/science/astronomy.cpp) directly. C++ is built with cl /O2 and, if Zig's clang is installed, with
clang++ -O3 -march=native, as in the main speed test.

Alankar's answers must be exactly the C++ (cl) ones. clang's maths library rounds a little differently, so its
answers must agree to within a second and a hundredth of a degree. The fastest of the runs counts.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from ..errors import BuildError
from .bench import BENCH_DIR, TARGET, build_alankar, build_clang, build_cpp, clang, machine


def time_it(exe: Path, runs: int, work: Path) -> tuple[float, str]:
    best, printed = float("inf"), ""
    for _ in range(runs):
        started = time.perf_counter()
        done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=600)
        took = time.perf_counter() - started
        if done.returncode != 0:
            raise BuildError(f"{exe.name} stopped: {done.stderr.decode(errors='replace')}".strip())
        best = min(best, took)
        printed = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    return best, printed


def close_enough(ours: str, theirs: str) -> bool:
    """The same passes, each time within a second and each elevation within a hundredth of a degree."""
    a, b = ours.splitlines(), theirs.splitlines()
    if len(a) != len(b) or a[-1:] != b[-1:]:
        return False
    for x, y in zip(a[:-1], b[:-1]):
        x, y = x.split(), y.split()
        if x[0] != y[0] or abs(float(x[-1]) - float(y[-1])) > 0.011:
            return False
        for k in (1, 3, 5):
            first = datetime.fromisoformat(f"{x[k]}T{x[k + 1]}")
            second = datetime.fromisoformat(f"{y[k]}T{y[k + 1]}")
            if abs((first - second).total_seconds()) > 1:
                return False
    return True


def run(runs: int, progress=lambda message: None) -> dict:
    with tempfile.TemporaryDirectory(prefix="alankar-bench-science-") as work:
        work = Path(work)
        shutil.copy(BENCH_DIR / "visual.tle", work / "visual.tle")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "passes.cpp", work / "passes_cpp.exe")
        has_clang = clang() is not None
        if has_clang:
            progress("Building the C++ version (clang++ -O3 -march=native)...")
            build_clang(BENCH_DIR / "passes.cpp", work / "passes_clang.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "passes.alk", work / "passes.exe")
        found = {}
        for name in ("passes", "passes_cpp", *(("passes_clang",) if has_clang else ())):
            progress(f"Running {name}.exe {runs} times...")
            found[name] = time_it(work / f"{name}.exe", runs, work)
    return found


def report(found: dict, runs: int) -> str:
    alankar, printed = found["passes"]
    cpp, cpp_printed = found["passes_cpp"]
    count = printed.splitlines()[-1] if printed else "?"
    lines = [f"Science speed test on {machine()}: every pass over Greenwich above 10 degrees, in the week after their "
             f"elements, of the 155 satellites in visual.tle ({count}); the fastest of {runs} runs each.", "",
             "| Program                          | Time     | Alankar / it |",
             "| ---                              | ---:     | ---:         |",
             f"| Alankar                          | {alankar:6.3f} s |              |",
             f"| C++, cl /O2                      | {cpp:6.3f} s | {alankar / cpp:12.2f} |"]
    if "passes_clang" in found:
        lines.append(f"| C++, clang++ -O3 -march=native   | {found['passes_clang'][0]:6.3f} s | "
                     f"{alankar / found['passes_clang'][0]:12.2f} |")
    ratio = alankar / cpp
    lines += ["", f"Alankar takes {ratio:.2f} times as long as C++ (cl) "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."),
              "Alankar and C++ (cl) found exactly the same passes." if printed == cpp_printed else
              "PROBLEM: Alankar's passes aren't exactly C++'s."]
    if "passes_clang" in found:
        clang_printed = found["passes_clang"][1]
        lines.append("clang's are the same too." if clang_printed == cpp_printed else
                     "clang's agree to within a second and a hundredth of a degree (its maths library rounds a "
                     "little differently)." if close_enough(clang_printed, cpp_printed) else
                     "PROBLEM: clang's passes differ.")
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Science speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    same = found["passes"][1] == found["passes_cpp"][1]
    return 0 if same and found["passes"][0] / found["passes_cpp"][0] <= TARGET else 1

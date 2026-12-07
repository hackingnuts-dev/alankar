"""`alankar bench --scheduling`: the time and scheduling pillar's speed test. What each kind of work with calendars
and dates costs (making 500 appointments, some repeating, and saving them as a calendar; reading it back as written;
working out every appointment in a year, repeats included; finding the third Monday and the last Friday of 2,400
months), in Alankar (bench/scheduling.alk) and in C++ (bench/scheduling.cpp). Calendars are read and written by
Alankar's own C, so the C++ calls the very same C functions, with the same values: the difference is what the Alankar
language adds around that work. Both print each kind's time for one, then what the work made (the appointments as
written, the appointments in the year, a sum of days): those must agree. C++ is built with cl /O2. Each program runs
in turn, runs times; for each kind the fastest counts. Nothing is put in Task Scheduler.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("make", "read", "expand", "dates")
NAMES = {"make": "make and save 500 appointments", "read": "read a calendar as written",
         "expand": "work out a year's appointments", "dates": "find 4,800 days of months"}
FACTS = 3


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.scheduling import HERE, SYSTEM_LIBRARIES, calendar_object, clock_object, common_object, tasks_object
    cl, env = msvc_environment()
    objects = [str(common_object()), str(clock_object()), str(tasks_object()), str(calendar_object())]
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/W0", "/utf-8", f"/I{HERE}",
                           str(source), *objects, f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}", "/link",
                           *SYSTEM_LIBRARIES],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    lines = printed.replace("\r\n", "\n").strip("\n").splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str]) -> bool:
    return len(ours) == FACTS and ours == theirs and all(line.strip() for line in ours)


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict:
    """Each program run in turn, runs times; the fastest time for each kind. Gives {name: (times, facts)}."""
    best: dict = {}
    facts: dict = {}
    for _ in range(runs):
        for name, exe in exes.items():
            done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=1800, stdin=subprocess.DEVNULL)
            if done.returncode != 0:
                raise BuildError(f"{exe.name} stopped: {(done.stdout + done.stderr).decode('utf-8', 'replace')}"
                                 .strip())
            times, facts[name] = parse(done.stdout.decode("utf-8", "replace"))
            if set(times) != set(KINDS):
                raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
            kept = best.setdefault(name, {})
            for kind, ms in times.items():
                kept[kind] = min(kept.get(kind, float("inf")), ms)
    return {name: (best[name], facts[name]) for name in best}


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("scheduling") as work:
        work = Path(work)
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "scheduling.alk", work / "scheduling.exe")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "scheduling.cpp", work / "scheduling_cpp.exe")
        progress(f"Running scheduling.exe and scheduling_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("scheduling", "scheduling_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["scheduling"]
    theirs, their_facts = found["scheduling_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Time and scheduling speed test on {machine()}: what one of each kind of work with calendars and dates "
             f"costs, the fastest of {runs} runs for each. Calendars are read and written by Alankar's own C, so C++ "
             f"(cl /O2) calls the same C functions with the same values: the difference is what the Alankar language "
             f"adds around the work.", "",
             "| Work                           | Alankar      | C++          | Alankar / C++ |",
             "| ---                            | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES[kind]:30} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':30} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."), ""]
    if same_work(facts, their_facts):
        lines.append(f"Both made the same: {facts[0]} appointments as written, {facts[1]} in the year with repeats "
                     f"worked out, and {facts[2]} days in all from each month's third Monday to its last Friday.")
    else:
        lines.append(f"PROBLEM: they made different things: Alankar {facts}, C++ {their_facts}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Time and scheduling speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ours, theirs = found["scheduling"], found["scheduling_cpp"]
    same = same_work(ours[1], theirs[1])
    return 0 if same and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1

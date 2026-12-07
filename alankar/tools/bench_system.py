"""`alankar bench --system`: the system and device pillar's speed test. What one reading of each kind costs (the
processor, memory, drives, the battery, the network, the graphics card, the running programs, the temperatures),
200 of each, in Alankar (bench/system.alk) and in C++ (bench/system.cpp), which calls the same Windows functions and
NVIDIA's management library directly. Both print each kind's time for one reading, then what doesn't change from one
moment to the next (threads, memory, how many drives, graphics cards and temperatures): those must agree, so they
read the same computer. C++ is built with cl /O2. For each kind the fastest of the runs counts; Alankar is judged on
the time for one of every kind of reading.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("processor", "memory", "drives", "battery", "network", "graphics_card", "running_programs", "temperatures")
NAMES = {"graphics_card": "graphics card", "running_programs": "running programs"}
FACTS = 5   # (threads, memory, drives, graphics cards, temperatures)


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    cl, env = msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", str(source), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}"], capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """Each kind's milliseconds for one reading, and the facts that follow."""
    lines = printed.replace("\r\n", "\n").strip().splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_computer(ours: list[str], theirs: list[str]) -> bool:
    """The same threads, memory (to a millionth), drives, graphics cards and temperatures."""
    if len(ours) != FACTS or len(theirs) != FACTS:
        return False
    try:
        return all(abs(float(a) - float(b)) <= 1e-6 * max(1.0, abs(float(b))) for a, b in zip(ours, theirs))
    except ValueError:
        return False


def time_kinds(exe: Path, runs: int, work: Path) -> tuple[dict[str, float], list[str]]:
    best: dict[str, float] = {}
    facts: list[str] = []
    for _ in range(runs):
        done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=900)
        if done.returncode != 0:
            raise BuildError(f"{exe.name} stopped: {done.stderr.decode(errors='replace')}".strip())
        times, facts = parse(done.stdout.decode("utf-8", "replace"))
        if set(times) != set(KINDS):
            raise BuildError(f"{exe.name} didn't time every kind of reading: {sorted(times)}")
        for kind, ms in times.items():
            best[kind] = min(best.get(kind, float("inf")), ms)
    return best, facts


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("system") as work:
        work = Path(work)
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "system.cpp", work / "system_cpp.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "system.alk", work / "system.exe")
        found = {}
        for name in ("system", "system_cpp"):
            progress(f"Running {name}.exe {runs} times (200 readings of each kind each time)...")
            found[name] = time_kinds(work / f"{name}.exe", runs, work)
    return found


def report(found: dict, runs: int) -> str:
    ours, facts = found["system"]
    theirs, their_facts = found["system_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"System speed test on {machine()}: what one reading of each kind costs, 200 of each kind, the fastest "
             f"of {runs} runs for each; C++ (cl /O2) calls the same Windows functions and NVIDIA's management "
             "library directly.", "",
             "| Reading              | Alankar     | C++         | Alankar / C++ |",
             "| ---                  | ---:        | ---:        | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES.get(kind, kind):20} | {a:8.4f} ms | {c:8.4f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':20} | {alankar:8.3f} ms | {cpp:8.3f} ms | {ratio:13.2f} |", "",
              f"One of every reading takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."),
              "Both read the same computer: the same threads, memory, drives, graphics cards and temperatures "
              f"({', '.join(facts)})." if same_computer(facts, their_facts) else
              f"PROBLEM: they read different things: Alankar {facts}, C++ {their_facts}."]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# System speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8", newline="\n")
    same = same_computer(found["system"][1], found["system_cpp"][1])
    return 0 if same and sum(found["system"][0].values()) / sum(found["system_cpp"][0].values()) <= TARGET else 1

"""`alankar bench --maps`: the maps and location pillar's speed test. What each kind of work with places and routes
costs (finding 10 towns by name; 100,000 distances over the globe; five routes by road; saving a route as GPX and
reading it back; drawing a map of it as a picture), in Alankar (bench/maps.alk) and in C++ (bench/maps.cpp). The work
is done by Alankar's own C, so the C++ calls the very same C functions with the same values: the difference is what
the Alankar language adds around that work. Both use the same map data ('alankar install maps'). C++ is built with
cl /O2. Each program runs in turn, runs times; for each kind the fastest counts.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("find", "distance", "route", "gpx", "picture")
NAMES = {"find": "find 10 towns by name", "distance": "100,000 distances", "route": "five routes by road",
         "gpx": "save a route as GPX, read it", "picture": "draw a map as a picture"}


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.maps import SYSTEM_LIBRARIES, bridge_object
    cl, env = msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/W0", "/utf-8", str(source),
                           str(bridge_object()), *SYSTEM_LIBRARIES, f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}"],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    times, facts = {}, []
    for line in printed.replace("\r\n", "\n").splitlines():
        if line.startswith("time "):
            _, kind, value = line.split(" ", 2)
            times[kind] = float(value)
        elif line.startswith("fact "):
            facts.append(line[5:])
    return times, facts


def same_work(ours: list[str], theirs: list[str]) -> bool:
    return ours == theirs and len(ours) == 4


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict:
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
    from ..bridges.maps import place_files
    with bench_folder("maps") as work:
        work = Path(work)
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "maps.alk", work / "maps.exe")  # (it puts the map data beside it)
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "maps.cpp", work / "maps_cpp.exe")
        place_files(work / "maps_cpp.exe", True)
        progress(f"Running maps.exe and maps_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("maps", "maps_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["maps"]
    theirs, their_facts = found["maps_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Maps and location speed test on {machine()}: what one of each kind of work with places and routes "
             f"costs, the fastest of {runs} runs for each. The work is done by Alankar's own C, so C++ (cl /O2) calls "
             f"the same C functions with the same values and the same map data: the difference is what the Alankar "
             f"language adds around the work.", "",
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
        points, km = facts[3].split()
        lines.append(f"Both found the same: the towns' latitudes add up to {facts[0]}, the mean distance between "
                     f"them is {facts[1]} km, the five routes are {facts[2]} km by road in all, and Paris to Berlin "
                     f"read back from GPX has {points} points and {km} km.")
    else:
        lines.append(f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    from ..bridges.maps import NOT_INSTALLED, data_folder
    if data_folder() is None:
        print(NOT_INSTALLED, file=sys.stderr)
        return 1
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Maps and location speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ours, theirs = found["maps"], found["maps_cpp"]
    return 0 if same_work(ours[1], theirs[1]) and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1

"""`alankar bench --robotics`: the robotics pillar's speed test. What a robot program's work costs (finding a ball in
the camera's picture, following a line for 10 simulated seconds, driving a square while watching the distance
sensor), in Alankar (bench/robotics.alk) and in C++ (bench/robotics.cpp), which drives the same core and simulator
(alankar/bridges/robotics/robotics_bridge.c, built with the same flags) by calling it directly. So the test measures
what Alankar adds: its sentences, the loops it writes for steps that take time, and the bridge calls. Both print
each kind's time for one, then where the work left the robot: those must agree. For each kind the fastest of the
runs counts; Alankar is judged on the time for one of every kind.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("camera", "line", "drive")
NAMES = {"camera": "find a ball (camera)", "line": "follow a line 10 s", "drive": "drive a square"}
FACTS = 8   # (found, its direction, x and y after the line, x, y and heading after the squares, bumps)


def descriptions(folder: Path) -> None:
    """robot.txt and world.txt: what the C++ gives the core and the simulator (the Alankar program has them built
    in, from the same files)."""
    from ..robots import find_robot, find_world
    (folder / "robot.txt").write_text(find_robot("rover").description(), encoding="utf-8", newline="\n")
    (folder / "world.txt").write_text(find_world("robot course", BENCH_DIR).text(), encoding="utf-8", newline="\n")


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.robotics import BRIDGE, FLAGS
    cl, env = msvc_environment()
    bridge = exe.with_name("robotics_bridge.obj")
    made = subprocess.run([str(cl), "/nologo", "/c", *FLAGS, str(BRIDGE), f"/Fo:{bridge}"], capture_output=True,
                          text=True, env=env, cwd=exe.parent)
    if made.returncode != 0:
        raise BuildError(f"cl couldn't build the robot core:\n{made.stdout}{made.stderr}".strip())
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/fp:precise", f"/I{BRIDGE.parent}",
                           str(source), str(bridge), f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}"],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """Each kind's milliseconds for one, and the facts that follow."""
    lines = printed.replace("\r\n", "\n").strip().splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str]) -> bool:
    """The ball found in the same direction, and the robot left in the same places (numbers compared as numbers)."""
    if len(ours) != FACTS or len(theirs) != FACTS or ours[0] != theirs[0] or ours[0] != "yes":
        return False
    try:
        return all(abs(float(a) - float(b)) < 1e-9 for a, b in zip(ours[1:], theirs[1:]))
    except ValueError:
        return False


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict[str, tuple[dict[str, float], list[str]]]:
    """Each program run in turn, one after the other, runs times (so a processor that speeds up or slows down as
    it warms, or a process put on a slower core, costs both alike); the fastest time for each kind."""
    best: dict[str, dict[str, float]] = {name: {} for name in exes}
    facts: dict[str, list[str]] = {}
    for _ in range(runs):
        for name, exe in exes.items():
            done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=900)
            if done.returncode != 0:
                raise BuildError(f"{exe.name} stopped: {(done.stdout + done.stderr).decode(errors='replace')}".strip())
            times, facts[name] = parse(done.stdout.decode("utf-8", "replace"))
            if set(times) != set(KINDS):
                raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
            for kind, ms in times.items():
                best[name][kind] = min(best[name].get(kind, float("inf")), ms)
    return {name: (best[name], facts[name]) for name in exes}


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("robotics") as work:
        work = Path(work)
        descriptions(work)
        progress("Building the C++ version (cl /O2, with the same robot core and simulator)...")
        build_cpp(BENCH_DIR / "robotics.cpp", work / "robotics_cpp.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "robotics.alk", work / "robotics.exe")
        progress(f"Running robotics.exe and robotics_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("robotics", "robotics_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["robotics"]
    theirs, their_facts = found["robotics_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Robotics speed test on {machine()}: what one of each kind of a robot program's work costs, in the "
             f"simulator, the fastest of {runs} runs for each; C++ (cl /O2) calls the same robot core and simulator "
             "directly.", "",
             "| Work                   | Alankar      | C++          | Alankar / C++ |",
             "| ---                    | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES.get(kind, kind):22} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':22} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."),
              f"Both found the red ball {float(facts[1]):.2f} degrees to the right, followed the line to "
              f"{float(facts[2]):.3f}, {float(facts[3]):.3f} metres and ended the squares at {float(facts[4]):.3f}, "
              f"{float(facts[5]):.3f} metres, facing {float(facts[6]):.2f} degrees."
              if same_work(facts, their_facts) else
              f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}."]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Robotics speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    same = same_work(found["robotics"][1], found["robotics_cpp"][1])
    return 0 if same and sum(found["robotics"][0].values()) / sum(found["robotics_cpp"][0].values()) <= TARGET else 1

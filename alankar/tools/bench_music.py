"""`alankar bench --music`: the sound and music pillar's speed test. What each kind of work with music costs (making
200 short notes; making a 64-note tune and fading it out; finding the pitch of a 2-second note; hearing the tune's
notes; finding a rhythm's tempo), in Alankar (bench/music.alk) and in C++ (bench/music.cpp). Music is made and heard
by Alankar's own C, so the C++ calls the very same C functions with the same values: the difference is what the
Alankar language adds around that work. Nothing is played and the microphone isn't used. C++ is built with cl /O2.
Each program runs in turn, runs times; for each kind the fastest counts.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("notes", "tune", "pitch", "heard", "tempo")
NAMES = {"notes": "make 200 short notes", "tune": "make a tune, fade it out", "pitch": "find a note's pitch",
         "heard": "hear a tune's 64 notes", "tempo": "find a rhythm's tempo"}


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.music import bridge_object
    cl, env = msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/W0", "/utf-8", str(source),
                           str(bridge_object()), f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}"],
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
    return ours == theirs and len(ours) == 4 and ours[1].startswith("A4 ") and ours[2] == "64" and ours[3] == "100"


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
    with bench_folder("music") as work:
        work = Path(work)
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "music.alk", work / "music.exe")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "music.cpp", work / "music_cpp.exe")
        progress(f"Running music.exe and music_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("music", "music_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["music"]
    theirs, their_facts = found["music_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Sound and music speed test on {machine()}: what one of each kind of work with music costs, the fastest "
             f"of {runs} runs for each. The work is done by Alankar's own C, so C++ (cl /O2) calls the same C "
             f"functions with the same values: the difference is what the Alankar language adds around the work.", "",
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
        lines.append(f"Both made and heard the same: {facts[0]} seconds of notes, the pitch {facts[1]} hertz, "
                     f"{facts[2]} notes heard in the tune, and a tempo of {facts[3]} beats a minute.")
    else:
        lines.append(f"PROBLEM: they made different things: Alankar {facts}, C++ {their_facts}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Sound and music speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ours, theirs = found["music"], found["music_cpp"]
    return 0 if same_work(ours[1], theirs[1]) and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1

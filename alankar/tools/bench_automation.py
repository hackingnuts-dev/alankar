"""`alankar bench --automation`: the automation pillar's speed test. What each kind of work costs (planning moves of
1,000 files into folders by type and showing the plan; planning, carrying out and undoing the same; reading a box in a
window; filling in two boxes), in Alankar (bench/automation.alk) and in C++ (bench/automation.cpp). Both are worked by
Alankar's own C, so the C++ calls the very same C functions with the same values, shows the same plans and reads the
same typed answers: the difference is what the Alankar language adds around that work. The window is the tests' own
small form (tests/automation_form.c), opened and closed by the programs; nothing else on the computer is touched, and
the files are made, moved and put back inside bench/build/automation. C++ is built with cl /O2. Each program runs in
turn, runs times; for each kind the fastest counts.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from ..own_folder import OWN_FOLDER
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("plan", "tidy", "read", "fill")
NAMES = {"plan": "plan 1,000 moves, show, no", "tidy": "tidy 1,000 files and undo",
         "read": "read a box in a window", "fill": "fill in two boxes"}
TYPED = b"no\n" * 5 + b"yes\n" * 10
FORM = OWN_FOLDER / "tests" / "automation_form.c"


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.automation import HERE, SYSTEM_LIBRARIES, common_object, files_object, ui_object
    cl, env = msvc_environment()
    objects = [str(common_object()), str(files_object()), str(ui_object())]
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/W0", "/utf-8", f"/I{HERE}",
                           str(source), *objects, f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}", "/link",
                           *SYSTEM_LIBRARIES],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def build_form(folder: Path) -> None:
    from ..bridges.build import compile_once
    exe = compile_once(FORM, ["/O2", "/MT", "/W3", "/DUNICODE", "/D_UNICODE"], output_suffix=".exe",
                       link_flags=["/SUBSYSTEM:WINDOWS", "user32.lib"], named="automation_form.exe")
    shutil.copy(exe, folder / "form.exe")


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """The times ('time plan 12.3') and facts ('fact ...') among the plans the program showed."""
    times, facts = {}, []
    for line in printed.replace("\r\n", "\n").splitlines():
        if line.startswith("time "):
            _, kind, value = line.split(" ", 2)
            times[kind] = float(value)
        elif line.startswith("fact "):
            facts.append(line[5:])
    return times, facts


def same_work(ours: list[str], theirs: list[str]) -> bool:
    return ours == theirs == ["1000 files back where they were", "total 42.50", "city Pune"]


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict:
    """Each program run in turn, runs times, each in a folder of its own; the fastest time for each kind. Gives
    {name: (times, facts)}."""
    best: dict = {}
    facts: dict = {}
    for _ in range(runs):
        for name, exe in exes.items():
            folder = work / f"run_{name}"
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir()
            shutil.copy(work / "form.exe", folder / "form.exe")
            done = subprocess.run([str(exe)], capture_output=True, cwd=folder, timeout=1800, input=TYPED)
            if done.returncode != 0:
                raise BuildError(f"{exe.name} stopped: {(done.stdout[-2000:] + done.stderr).decode('utf-8', 'replace')}"
                                 .strip())
            times, facts[name] = parse(done.stdout.decode("utf-8", "replace"))
            if set(times) != set(KINDS):
                raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
            kept = best.setdefault(name, {})
            for kind, ms in times.items():
                kept[kind] = min(kept.get(kind, float("inf")), ms)
    return {name: (best[name], facts[name]) for name in best}


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("automation") as work:
        work = Path(work)
        progress("Building the test window...")
        build_form(work)
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "automation.alk", work / "automation.exe")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "automation.cpp", work / "automation_cpp.exe")
        progress(f"Running automation.exe and automation_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("automation", "automation_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["automation"]
    theirs, their_facts = found["automation_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Automation speed test on {machine()}: what one of each kind of work with files and windows costs, the "
             f"fastest of {runs} runs for each. The work is done by Alankar's own C (with Windows' UI Automation), so "
             f"C++ (cl /O2) calls the same C functions with the same values: the difference is what the Alankar "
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
        lines.append("Both did the same: every one of the 1,000 files was back where it was after each undo, the "
                     "box read held 42.50, and the box filled in held Pune.")
    else:
        lines.append(f"PROBLEM: they did different things: Alankar {facts}, C++ {their_facts}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Automation speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ours, theirs = found["automation"], found["automation_cpp"]
    same = same_work(ours[1], theirs[1])
    return 0 if same and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1

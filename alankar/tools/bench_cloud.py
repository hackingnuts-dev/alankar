"""`alankar bench --cloud`: the cloud pillar's speed test. What each kind of work in the cloud costs (putting a file
there; listing the cloud files; fetching one; running a cloud function on one; listing everything made), in Alankar
(bench/cloud.alk) and in C++ (bench/cloud.cpp). The work is done by Alankar's own C, so the C++ calls the very same C
functions with the same values: the difference is what the Alankar language adds around that work (including asking
before each upload, as both do). Both run against a fake AWS on this computer (alankar/bridges/cloud/fake.py), never
against AWS itself: nothing is made in anyone's account, and the internet's ups and downs don't count. C++ is built
with cl /O2. Each program runs in turn, runs times; for each kind the fastest counts.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("upload", "list", "fetch", "run", "everything")
NAMES = {"upload": "put a file in the cloud", "list": "list the cloud files", "fetch": "fetch a cloud file",
         "run": "run a cloud function", "everything": "list everything made"}
NOTES = "\n".join(["Alankar measures its own work here, not the internet's."] * 40)  # (2,239 bytes; no newline at
#                                                                                      the end, which 'read' leaves out)
TYPED = b"yes\n" * 40  # (each question the Alankar program asks, answered)


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.cloud import SYSTEM_LIBRARIES, bridge_object
    cl, env = msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/W0", "/utf-8", str(source),
                           str(bridge_object()), *SYSTEM_LIBRARIES, f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}"],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    times, facts = {}, []
    for line in printed.replace("\r\n", "\n").splitlines():
        line = line.rsplit("Type yes to go ahead: ", 1)[-1].rsplit("Type yes to make it: ", 1)[-1]
        if line.startswith("time "):
            _, kind, value = line.split(" ", 2)
            times[kind] = float(value)
        elif line.startswith("fact "):
            facts.append(line[5:])
    return times, facts


def same_work(ours: list[str], theirs: list[str]) -> bool:
    return ours == theirs and len(ours) == 4


def time_kinds(exes: dict[str, Path], runs: int, work: Path, environment: dict) -> dict:
    best: dict = {}
    facts: dict = {}
    for _ in range(runs):
        for name, exe in exes.items():
            done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=1800, input=TYPED,
                                  env=environment)
            if done.returncode != 0:
                raise BuildError(f"{exe.name} stopped: {(done.stdout + done.stderr).decode('utf-8', 'replace')}"
                                 .strip()[-2000:])
            times, facts[name] = parse(done.stdout.decode("utf-8", "replace"))
            if set(times) != set(KINDS):
                raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
            kept = best.setdefault(name, {})
            for kind, ms in times.items():
                kept[kind] = min(kept.get(kind, float("inf")), ms)
    return {name: (best[name], facts[name]) for name in best}


def run(runs: int, progress=lambda message: None) -> dict:
    from ..bridges.cloud.fake import FakeAws
    with bench_folder("cloud") as work:
        work = Path(work)
        (work / "bench_notes.txt").write_bytes(NOTES.encode("utf-8"))
        progress("Building the Alankar version (and its cloud function, for WebAssembly)...")
        build_alankar(BENCH_DIR / "cloud.alk", work / "cloud.exe")  # (bench_count.function.zip beside it)
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "cloud.cpp", work / "cloud_cpp.exe")
        fake = FakeAws().start()
        try:
            environment = {**os.environ, **fake.environment(), "ALANKAR_HOME": str(work / "home")}
            progress(f"Running cloud.exe and cloud_cpp.exe in turn against a fake AWS, {runs} times each...")
            found = time_kinds({name: work / f"{name}.exe" for name in ("cloud", "cloud_cpp")}, runs, work,
                               environment)
            if fake.buckets or fake.functions or fake.refused_signatures:
                raise BuildError("The speed test left something in the fake AWS, or a request was refused.")
            return found
        finally:
            fake.stop()


def report(found: dict, runs: int) -> str:
    ours, facts = found["cloud"]
    theirs, their_facts = found["cloud_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Cloud speed test on {machine()}: what one of each kind of work in the cloud costs, the fastest of "
             f"{runs} runs for each, against a fake AWS on this computer (so the internet doesn't count). The work is "
             f"done by Alankar's own C, so C++ (cl /O2) calls the same C functions with the same values: the "
             f"difference is what the Alankar language adds around the work.", "",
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
        lines.append(f"Both found the same: {facts[0]} cloud file listed, {facts[1]} bytes fetched, {facts[2]} words "
                     f"counted in the cloud, and {facts[3]} things made in all, then cleaned up.")
    else:
        lines.append(f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    import sys
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Cloud speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8", newline="\n")
    ours, theirs = found["cloud"], found["cloud_cpp"]
    return 0 if same_work(ours[1], theirs[1]) and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1

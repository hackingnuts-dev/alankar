"""`alankar bench --signals`: the signals pillar's speed test. What each kind of work with sounds costs (reading a
minute of sound from a WAV file, making a minute's tone, the strongest frequency of a minute, its events, saving it,
and naming what is heard in half a minute), in Alankar (bench/signals.alk) and in C++ (bench/signals.cpp), which uses
the same methods, and the same model (BirdNET+ V3.0, "Powered by BirdNET") through the same ONNX Runtime. Both print
each kind's time for one, then what the work found (the strongest frequency, how many events, when the first starts,
how many sounds were named, and the first): those must agree. C++ is built with cl /O2. For each kind the fastest of
the runs counts; Alankar is judged on the time for one of every kind.
"""

from __future__ import annotations

import math
import random
import struct
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("load", "tone", "strongest", "events", "save", "identify")
NAMES = {"load": "read a minute's WAV", "tone": "make a minute's tone", "strongest": "strongest frequency",
         "events": "events in a minute", "save": "save a minute's WAV", "identify": "name 30 s of sounds"}
FACTS = 5   # (the strongest frequency, how many events, the first's start, how many named, the first named)
RATE = 32000


def data_file(folder: Path) -> None:
    """data.wav: a minute at 32,000 samples a second, 16 bits: quiet noise, with made-up two-note calls, rising
    sweeps and short tones in it, the same every time."""
    chance = random.Random(2026)
    samples = [0.003 * chance.gauss(0, 1) for _ in range(60 * RATE)]

    def add(at: float, seconds: float, frequency, loudness: float) -> None:
        start, n, phase = int(at * RATE), int(seconds * RATE), 0.0
        for i in range(n):
            t = i / RATE
            envelope = min(1.0, t / 0.02, (seconds - t) / 0.04)
            samples[start + i] += loudness * envelope * math.sin(phase)
            phase += 2 * math.pi * frequency(i / n) / RATE

    for second in range(0, 20):  # a cuckoo-like call, once a second
        add(second + 0.5, 0.15, lambda x: 630 - 19 * x, 0.3)
        add(second + 0.75, 0.25, lambda x: 542 - 16 * x, 0.3)
    for k in range(10):  # rising sweeps
        add(21 + 2 * k, 0.4, lambda x: 2000 + 3000 * x, 0.2)
    for k in range(15):  # short tones
        add(41.2 + 1.2 * k, 0.1, lambda x, f=1000 + 200 * k: f, 0.25)
    data = struct.pack(f"<{len(samples)}h", *(max(-32768, min(32767, round(s * 32768))) for s in samples))
    head = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE,
                                                                                     RATE * 2, 2, 16)
            + b"data" + struct.pack("<I", len(data)))
    (folder / "data.wav").write_bytes(head + data)


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.signals import place_files
    from .install import onnxruntime_folder
    cl, env = msvc_environment()
    ort = onnxruntime_folder()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", f"/I{ort / 'include'}",
                           str(source), f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}", "/link",
                           str(ort / "lib" / "onnxruntime.lib")], capture_output=True, text=True, env=env,
                          cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())
    place_files(exe)  # (onnxruntime.dll and the sound model, as an Alankar program has them)


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """Each kind's milliseconds for one, and the facts that follow."""
    lines = printed.replace("\r\n", "\n").strip().splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str]) -> bool:
    """The same strongest frequency, events, first event and names (numbers compared as numbers)."""
    if len(ours) != FACTS or len(theirs) != FACTS:
        return False
    try:
        numbers_agree = all(abs(float(a) - float(b)) < 1e-9 for a, b in zip(ours[:4], theirs[:4]))
    except ValueError:
        return False
    return numbers_agree and ours[4] == theirs[4] and int(ours[1]) > 0 and int(ours[3]) > 0


def time_kinds(exe: Path, runs: int, work: Path) -> tuple[dict[str, float], list[str]]:
    best: dict[str, float] = {}
    facts: list[str] = []
    for _ in range(runs):
        done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=900)
        if done.returncode != 0:
            raise BuildError(f"{exe.name} stopped: {(done.stdout + done.stderr).decode(errors='replace')}".strip())
        times, facts = parse(done.stdout.decode("utf-8", "replace"))
        if set(times) != set(KINDS):
            raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
        for kind, ms in times.items():
            best[kind] = min(best.get(kind, float("inf")), ms)
    return best, facts


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("signals") as work:
        work = Path(work)
        progress("Writing the minute of sound both work on...")
        data_file(work)
        progress("Building the C++ version (cl /O2, with ONNX Runtime)...")
        build_cpp(BENCH_DIR / "signals.cpp", work / "signals_cpp.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "signals.alk", work / "signals.exe")
        found = {}
        for name in ("signals", "signals_cpp"):
            progress(f"Running {name}.exe {runs} times...")
            found[name] = time_kinds(work / f"{name}.exe", runs, work)
    return found


def report(found: dict, runs: int) -> str:
    ours, facts = found["signals"]
    theirs, their_facts = found["signals_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Signals speed test on {machine()}: what one of each kind of work with sounds costs, the fastest of "
             f"{runs} runs for each; C++ (cl /O2) uses the same methods, and the same model (BirdNET+ V3.0, powered "
             "by BirdNET) through the same ONNX Runtime.", "",
             "| Work                   | Alankar      | C++          | Alankar / C++ |",
             "| ---                    | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES.get(kind, kind):22} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':22} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."),
              f"Both found the same: the strongest frequency ({facts[0]} hertz), {facts[1]} events (the first at "
              f"{facts[2]} seconds), and {facts[3]} sounds named in the first half minute (the first: {facts[4]})."
              if same_work(facts, their_facts) else
              f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}."]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Signals speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    same = same_work(found["signals"][1], found["signals_cpp"][1])
    return 0 if same and sum(found["signals"][0].values()) / sum(found["signals_cpp"][0].values()) <= TARGET else 1

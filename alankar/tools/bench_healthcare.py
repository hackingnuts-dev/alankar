"""`alankar bench --healthcare`: the healthcare pillar's speed test. What each kind of work with heart signals costs
(reading half an hour of record 119 of the MIT-BIH Arrhythmia Database, making up half an hour of heart signal, and
finding the beats in the record, with which look irregular; and reading a CT series of 120 DICOM slices that the
harness writes itself), in Alankar (bench/healthcare.alk) and in C++
(bench/healthcare.cpp), which uses the same methods. Both print each kind's time for one, then what the work found
(how many beats, how many look irregular, the heart rate, the first irregular beat's time and why, how many beats
are marked, how many of the made up signal's beats look irregular; the series' slices, depth and two of its
values): those must agree. C++ is built with cl /O2. The
two programs run in turn; for each kind the fastest of the runs counts; Alankar is judged on the time for one of
every kind. An educational tool, not a medical device.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("load", "made", "beats", "scan")
NAMES = {"load": "read half an hour", "made": "make up half an hour", "beats": "find its beats",
         "scan": "read a 120-slice CT"}
FACTS = 11  # (beats, irregular, heart rate, first irregular's time, its why, marked, made up's irregular;
            #  the scan's slices, depth, value at 128, 128 on slice 60, value at 10, 200 on slice 7)
SLICES, SIDE = 120, 256
RECORD = BENCH_DIR.parent / "examples" / "heart" / "mitdb"


def data_files(folder: Path) -> None:
    """Record 119, with its notice and licence (ODC-By 1.0)."""
    for name in ("119.hea", "119.dat", "119.atr", "NOTICE.txt", "LICENSE-ODC-By-1.0.txt"):
        shutil.copy2(RECORD / name, folder / name)


def stored_value(x: int, y: int, k: int) -> int:
    """The series' stored value at pixel (x, y) of slice k (all from 1); its value is this minus 1024."""
    return (x * 3 + y * 7 + k * 11) % 3000


def scan_files(folder: Path) -> None:
    """A CT series written as a scanner would (explicit VR little endian, 2.5 millimetres apart, rescaled by an
    intercept of minus 1024), its files named in an order that isn't the slices' own."""
    import struct
    import zlib

    def element(group, number, vr, value: bytes) -> bytes:
        if len(value) % 2:
            value += b"\0" if vr in ("UI", "OB") else b" "
        if vr in ("OB", "OW"):
            return struct.pack("<HH2sHI", group, number, vr.encode(), 0, len(value)) + value
        return struct.pack("<HH2sH", group, number, vr.encode(), len(value)) + value

    study = folder / "study"
    study.mkdir()
    row = [0] * SIDE
    for k in range(1, SLICES + 1):
        meta = element(2, 0x0001, "OB", b"\0\1") + element(2, 0x0010, "UI", b"1.2.840.10008.1.2.1")
        meta = element(2, 0x0000, "UL", struct.pack("<I", len(meta))) + meta
        pixels = bytearray()
        for y in range(1, SIDE + 1):
            for x in range(1, SIDE + 1):
                row[x - 1] = stored_value(x, y, k)
            pixels += struct.pack(f"<{SIDE}h", *row)
        body = (element(0x0008, 0x0060, "CS", b"CT") + element(0x0020, 0x000E, "UI", b"1.2.3.4")
                + element(0x0020, 0x0032, "DS", f"-128\\-128\\{2.5 * k}".encode())
                + element(0x0020, 0x0037, "DS", b"1\\0\\0\\0\\1\\0")
                + element(0x0028, 0x0002, "US", struct.pack("<H", 1))
                + element(0x0028, 0x0004, "CS", b"MONOCHROME2")
                + element(0x0028, 0x0010, "US", struct.pack("<H", SIDE))
                + element(0x0028, 0x0011, "US", struct.pack("<H", SIDE))
                + element(0x0028, 0x0030, "DS", b"0.5\\0.5")
                + element(0x0028, 0x0100, "US", struct.pack("<H", 16))
                + element(0x0028, 0x0101, "US", struct.pack("<H", 16))
                + element(0x0028, 0x0103, "US", struct.pack("<H", 1))
                + element(0x0028, 0x1052, "DS", b"-1024") + element(0x0028, 0x1053, "DS", b"1")
                + element(0x7FE0, 0x0010, "OW", bytes(pixels)))
        name = f"IM{zlib.crc32(str(k).encode()):08x}.dcm"  # (an order unrelated to the slices')
        (study / name).write_bytes(b"\0" * 128 + b"DICM" + meta + body)


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    cl, env = msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/fp:precise", str(source),
                           f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}"], capture_output=True, text=True, env=env,
                          cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """Each kind's milliseconds for one, and the facts that follow (the notice, if shown first, is left out)."""
    lines = [line for line in printed.replace("\r\n", "\n").strip().splitlines()
             if not line.startswith("Educational tool")]
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str]) -> bool:
    """The same beats, irregular beats, heart rate, first irregular beat and marks (numbers compared as numbers)."""
    if len(ours) != FACTS or len(theirs) != FACTS or ours[4] != theirs[4]:
        return False
    try:
        numbers = [i for i in range(FACTS) if i != 4]
        agree = all(abs(float(ours[i]) - float(theirs[i])) < 1e-9 for i in numbers)
    except ValueError:
        return False
    return agree and int(ours[0]) > 0 and int(ours[1]) > 0


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict[str, tuple[dict[str, float], list[str]]]:
    """Each program run in turn, runs times (so a processor that speeds up or slows down as it warms costs both
    alike); the fastest time for each kind."""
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
    with bench_folder("healthcare") as work:
        work = Path(work)
        data_files(work)
        progress(f"Writing a CT series of {SLICES} DICOM slices...")
        scan_files(work)
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "healthcare.cpp", work / "healthcare_cpp.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "healthcare.alk", work / "healthcare.exe")
        progress(f"Running healthcare.exe and healthcare_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("healthcare", "healthcare_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["healthcare"]
    theirs, their_facts = found["healthcare_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Healthcare speed test on {machine()}: what one of each kind of work with heart signals costs, the "
             f"fastest of {runs} runs for each; C++ (cl /O2) uses the same methods. (An educational tool, not a "
             "medical device.)", "",
             "| Work                   | Alankar      | C++          | Alankar / C++ |",
             "| ---                    | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES.get(kind, kind):22} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':22} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."),
              f"Both found the same in record 119: {facts[0]} beats ({facts[5]} marked), {facts[1]} of them looking "
              f"irregular (the first at {facts[3]} seconds: {facts[4]}), a heart rate of {facts[2]} beats a minute; "
              f"and {facts[6]} irregular beats in the made up half hour; a CT series of {facts[7]} slices, "
              f"{facts[8]} millimetres deep, read the same."
              if same_work(facts, their_facts) else
              f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}."]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Healthcare speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    same = same_work(found["healthcare"][1], found["healthcare_cpp"][1])
    return 0 if same and sum(found["healthcare"][0].values()) / sum(found["healthcare_cpp"][0].values()) <= TARGET else 1

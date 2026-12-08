"""`alankar bench --vision`: the images and vision pillar's speed test. What each kind of work with pictures costs
(reading a 960 by 881 JPEG; making an edited copy: scaled to half, turned 30 degrees, in sepia, blurred and
sharpened; saving it as a JPEG; finding the faces in a photo, the things in another and the text in a sign), in
Alankar (bench/vision.alk) and in C++ (bench/vision.cpp), which uses the same methods, the same stb_image files and
the same ONNX Runtime and models. Both print each kind's time for one, then what the work found (the photo's and
the edited copy's sizes; how many faces, and where the first is and how sure; how many things, and the surest's
name, place and confidence; the sign's words): those must agree, and the edited copy each saves as a BMP must be the
same bytes. C++ is built with cl /O2. The two programs run in turn; for each kind the fastest of the runs counts;
Alankar is judged on the time for one of every kind.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("load", "edit", "save", "faces", "things", "text")
NAMES = {"load": "read a JPEG", "edit": "edit a copy", "save": "save a JPEG", "faces": "find the faces",
         "things": "find the things", "text": "read the text"}
FACTS = 15  # (width, height, edited width, edited height; faces, first's x, y, width, height, confidence; things,
            #  surest's name, x, confidence) and the text's lines (at least one)
TEXT_AT = 14
PHOTOS = BENCH_DIR.parent / "examples" / "photos"


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.vision import _stb
    from .install import onnxruntime_folder
    cl, env = msvc_environment()
    ort = onnxruntime_folder()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/fp:precise", "/W0",
                           f"/I{_stb()}", f"/I{ort / 'include'}", str(source), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}", "/link", str(ort / "lib" / "onnxruntime.lib")],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """Each kind's milliseconds for one, and the facts that follow."""
    lines = printed.replace("\r\n", "\n").strip("\n").splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str]) -> bool:
    """The same sizes, faces, things and words (numbers compared as numbers), and something found."""
    if len(ours) < FACTS or len(ours) != len(theirs) or ours[11] != theirs[11] or ours[TEXT_AT:] != theirs[TEXT_AT:]:
        return False
    try:
        numbers = [i for i in range(TEXT_AT) if i != 11]
        agree = all(abs(float(ours[i]) - float(theirs[i])) < 1e-9 for i in numbers)
    except ValueError:
        return False
    return agree and int(ours[4]) > 0 and int(ours[10]) > 0 and any(line.strip() for line in ours[TEXT_AT:])


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict[str, tuple[dict[str, float], list[str]]]:
    """Each program run in turn, runs times; the fastest time for each kind."""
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
    with bench_folder("vision") as work:
        work = Path(work)
        for name in ("crew.jpg", "astronaut_and_dogs.jpg", "sign.png"):
            shutil.copy2(PHOTOS / name, work / name)
        progress("Building the Alankar version (it puts ONNX Runtime and the models beside it)...")
        build_alankar(BENCH_DIR / "vision.alk", work / "vision.exe")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "vision.cpp", work / "vision_cpp.exe")
        progress(f"Running vision.exe and vision_cpp.exe in turn, {runs} times each...")
        found = time_kinds({name: work / f"{name}.exe" for name in ("vision", "vision_cpp")}, runs, work)
        same_picture = (work / "alankar.bmp").read_bytes() == (work / "cpp.bmp").read_bytes()
        return {**found, "same picture": same_picture}


def report(found: dict, runs: int) -> str:
    ours, facts = found["vision"]
    theirs, their_facts = found["vision_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Images and vision speed test on {machine()}: what one of each kind of work with pictures costs, the "
             f"fastest of {runs} runs for each; C++ (cl /O2) uses the same methods, libraries and models.", "",
             "| Work                   | Alankar      | C++          | Alankar / C++ |",
             "| ---                    | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES.get(kind, kind):22} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':22} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met).")]
    if same_work(facts, their_facts) and found.get("same picture", True):
        words = " / ".join(line for line in facts[TEXT_AT:] if line.strip())
        lines.append(f"Both found the same: a {facts[0]} by {facts[1]} photo, edited to {facts[2]} by {facts[3]} "
                     f"(the same pixels); {facts[4]} faces; {facts[10]} things, the surest a {facts[11]} "
                     f"({facts[13]}); the sign reads \"{words}\".")
    else:
        lines.append(f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}"
                     + ("" if found.get("same picture", True) else "; the edited pictures differ") + ".")
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Images and vision speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    same = same_work(found["vision"][1], found["vision_cpp"][1]) and found["same picture"]
    return 0 if same and sum(found["vision"][0].values()) / sum(found["vision_cpp"][0].values()) <= TARGET else 1

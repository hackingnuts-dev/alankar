"""`alankar bench --speech`: the speech and language pillar's speed test. What each kind of work with speech costs
(hearing an 11 second recording, on the graphics card and on the processor; translating two sentences into Hindi and
one back into English; reading a sentence aloud into a sound; finding which of five commands was said), in Alankar
(bench/speech.alk) and in C++ (bench/speech.cpp), which uses the same methods, the same whisper.cpp, Whisper model,
ONNX Runtime and translators, and the same Windows voice. Both print each kind's time for one, then what the work
found (the words heard, the two translations, the spoken sound's length, the command): those must agree. C++ is
built with cl /O2. Each program runs twice in turn, once with the graphics card and once told to use the processor
(ALANKAR_SPEECH_DEVICE=processor); for each kind the fastest of the runs counts. Alankar is judged on the time for one
of every kind, on the graphics card. The recording is whisper.cpp's own sample (samples/jfk.wav in its pinned source
archive, which 'alankar install speech' keeps): President Kennedy's inaugural address, a public-domain recording.
"""

from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("hear", "translate", "back", "speak", "command")
NAMES = {"hear": "hear 11 s of speech", "translate": "translate into Hindi", "back": "translate into English",
         "speak": "read a sentence aloud", "command": "find the command"}
FACTS = 5


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.speech import _installed
    from .install import onnxruntime_folder
    cl, env = msvc_environment()
    ort, whisper = onnxruntime_folder(), _installed() / "whisper"
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/fp:precise", "/W0", "/utf-8",
                           f"/I{ort / 'include'}", f"/I{whisper / 'include'}", str(source), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}", "/link", str(ort / "lib" / "onnxruntime.lib"),
                           *(str(whisper / "lib" / lib) for lib in ("whisper.lib", "ggml.lib", "ggml-base.lib")),
                           "ole32.lib", "sapi.lib"],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def recording(there: Path) -> None:
    """jfk.wav, from whisper.cpp's pinned source archive."""
    from .install import speech_pinned, whisper_source_download
    archive = whisper_source_download().cached
    if not archive.exists():
        raise BuildError("The speed test hears whisper.cpp's own sample recording, from its source archive, which "
                         "isn't in the cache. Run 'alankar install speech' first.")
    with zipfile.ZipFile(archive) as z:
        there.write_bytes(z.read(f"{speech_pinned()['whisper_cpp']['folder']}/samples/jfk.wav"))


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
    """Each program run in turn, on the graphics card and on the processor, runs times; the fastest time for each
    kind. Gives {(name, device): (times, facts)}."""
    best: dict = {}
    facts: dict = {}
    for _ in range(runs):
        for device in ("card", "processor"):
            for name, exe in exes.items():
                env = dict(os.environ)
                env.pop("ALANKAR_SPEECH_DEVICE", None)
                if device == "processor":
                    env["ALANKAR_SPEECH_DEVICE"] = "processor"
                done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=1800, env=env)
                if done.returncode != 0:
                    raise BuildError(f"{exe.name} stopped: "
                                     f"{(done.stdout + done.stderr).decode('utf-8', 'replace')}".strip())
                times, facts[name, device] = parse(done.stdout.decode("utf-8", "replace"))
                if set(times) != set(KINDS):
                    raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
                kept = best.setdefault((name, device), {})
                for kind, ms in times.items():
                    kept[kind] = min(kept.get(kind, float("inf")), ms)
    return {key: (best[key], facts[key]) for key in best}


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("speech") as work:
        work = Path(work)
        recording(work / "jfk.wav")
        progress("Building the Alankar version (it puts whisper.cpp, Whisper and the translators beside it)...")
        build_alankar(BENCH_DIR / "speech.alk", work / "speech.exe")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "speech.cpp", work / "speech_cpp.exe")
        progress(f"Running speech.exe and speech_cpp.exe in turn, on the graphics card and on the processor, {runs} "
                 f"times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("speech", "speech_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    from .install import speech_has_vulkan
    ours, facts = found["speech", "card"]
    theirs, their_facts = found["speech_cpp", "card"]
    ours_cpu, facts_cpu = found["speech", "processor"]
    theirs_cpu, _ = found["speech_cpp", "processor"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    card = "the graphics card" if speech_has_vulkan() else "the processor (no Vulkan build)"
    lines = [f"Speech and language speed test on {machine()}: what one of each kind of work with speech costs, the "
             f"fastest of {runs} runs for each; C++ (cl /O2) uses the same methods, libraries and models. Speech is "
             f"heard on {card}; translating runs on the processor (ONNX Runtime), and reading aloud is Windows' "
             f"own voice.", "",
             "| Work                    | Alankar      | C++          | Alankar / C++ |",
             "| ---                     | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES[kind]:23} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':23} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."), "",
              "Hearing the same 11 seconds on the processor instead:", "",
              "| Hearing                 | Alankar      | C++          |",
              "| ---                     | ---:         | ---:         |",
              f"| {'on ' + ('the graphics card' if speech_has_vulkan() else 'the processor'):23} | "
              f"{ours['hear']:9.1f} ms | {theirs['hear']:9.1f} ms |",
              f"| {'on the processor':23} | {ours_cpu['hear']:9.1f} ms | {theirs_cpu['hear']:9.1f} ms |", "",
              f"The graphics card hears it {ours_cpu['hear'] / ours['hear']:.1f} times as fast as the processor "
              f"(in Alankar; {theirs_cpu['hear'] / theirs['hear']:.1f} times in C++).", ""]
    if same_work(facts, their_facts) and facts_cpu[0] == facts[0]:
        lines.append(f"Both found the same: heard \"{facts[0]}\"; translated into \"{facts[1]}\" and back into "
                     f"\"{facts[2]}\"; read aloud in {int(facts[3]) / 10:.1f} seconds; the command was "
                     f"\"{facts[4]}\". The processor heard the same words as the card.")
    else:
        lines.append(f"PROBLEM: they found different things: Alankar {facts}, C++ {their_facts}, Alankar on the "
                     f"processor {facts_cpu}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # (the translations are in Devanagari)
    print(text)
    if markdown:
        markdown.write_text("# Speech and language speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ours, theirs = found["speech", "card"], found["speech_cpp", "card"]
    same = same_work(ours[1], theirs[1])
    return 0 if same and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1

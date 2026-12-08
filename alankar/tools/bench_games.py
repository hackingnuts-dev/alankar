"""`alankar bench --games`: the games pillar's speed test. Coin Run (examples/coin_run/coin_run.alk) against the
same game in C++ with the same raylib (bench/coin_run.cpp), built from the same raylib library.

Both are run the same way, with the same keys pressed at the same frames (ALANKAR_GAME_INPUT), each frame
standing for 1/60 of a second (ALANKAR_GAME_STEP), so both play exactly the same game; their last frames must be
the same picture, pixel for pixel. Two measurements:

- Uncapped: frames aren't held to 60 a second, so they show how long one really takes, start to finish (the
  game's steps, raylib sending the drawing to the graphics card, and showing it). The target: Alankar's frames
  within 10% of C++. "Work" is shown too: the game's own steps, from the frame's start until it ends (raylib
  only collects what is drawn until then, and sends it to the card when the frame ends).
- At 60 frames a second, as a game is played: how steady the frames are.

The runs alternate between the two, and the fastest run of each counts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, machine, speed_test_about

GAME = BENCH_DIR.parent / "examples" / "coin_run" / "coin_run.alk"
FRAMES = 3000      # uncapped
STEADY = 600       # at 60 a second (10 seconds)


def keys(frames: int) -> str:
    """The keys pressed: run right, then left, in turns of 6 seconds, jumping every 50 frames."""
    events = []
    for start in range(2, frames, 360):
        key = 262 if (start // 360) % 2 == 0 else 263  # right, left
        events += [f"{start}:key {key} down", f"{min(start + 359, frames)}:key {key} up"]
    for when in range(30, frames, 50):
        events += [f"{when}:key 32 down", f"{when + 1}:key 32 up"]
    return "; ".join(events)


@dataclass
class Side:
    runs: list[dict] = field(default_factory=list)  # each run's ALANKAR_GAME_STATS
    steady: dict = field(default_factory=dict)

    def best(self, what: str) -> float:
        return min(run[what] for run in self.runs)


@microsofts_objects
def build_cpp(exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.games import SYSTEM_LIBRARIES, raylib_library, raylib_source
    cl, env = msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", f"/I{raylib_source()}",
                           str(BENCH_DIR / "coin_run.cpp"), f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}", "/link",
                           str(raylib_library()), *SYSTEM_LIBRARIES, "user32.lib", "gdi32.lib", "shell32.lib"],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build coin_run.cpp:\n{done.stdout}{done.stderr}".strip())


def play(exe: Path, settings: dict) -> tuple[dict, str]:
    env = dict(os.environ)
    env.update({name: str(value) for name, value in settings.items()})
    done = subprocess.run([str(exe)], capture_output=True, text=True, env=env, cwd=GAME.parent, timeout=600)
    if done.returncode != 0:
        raise RuntimeError(f"{exe.name} didn't work:\n{done.stdout}{done.stderr}".strip())
    for line in done.stderr.splitlines():
        if line.startswith("ALANKAR_GAME_STATS "):
            return json.loads(line.split(" ", 1)[1]), done.stderr
    raise RuntimeError(f"{exe.name} didn't say how long its frames took:\n{done.stderr}".strip())


def graphics_card(exe: Path) -> str:
    _, said = play(exe, {"ALANKAR_GAME_FRAMES": 2, "ALANKAR_GAME_LOG": 1, "ALANKAR_GAME_STATS": 1})
    for line in said.splitlines():
        if "Renderer:" in line:
            return line.split("Renderer:", 1)[1].strip()
    return "the graphics card"


def run(runs: int, progress=lambda message: None) -> tuple[Side, Side, str, bool]:
    from ..compiler import build, read_source
    alankar, cpp = Side(), Side()
    with bench_folder("games") as work:
        work = Path(work)
        progress("Building the C++ version against raylib...")
        cpp_exe = work / "coin_run_cpp.exe"
        build_cpp(cpp_exe)
        progress("Building the Alankar version...")
        alk_exe = build(read_source(GAME), work / "coin_run.exe", optimise=3, about=speed_test_about(), path=GAME).exe
        card = graphics_card(alk_exe)
        uncapped = {"ALANKAR_GAME_FRAMES": FRAMES, "ALANKAR_GAME_STEP": 1 / 60, "ALANKAR_GAME_STATS": 1,
                    "ALANKAR_GAME_INPUT": keys(FRAMES)}
        for i in range(runs):
            for side, exe in ((alankar, alk_exe), (cpp, cpp_exe)):
                shot = work / f"{exe.stem}.png"
                stats, _ = play(exe, {**uncapped, "ALANKAR_GAME_SCREENSHOT": shot})
                side.runs.append(stats)
            progress(f"Run {i + 1} of {runs}: a frame takes Alankar {alankar.runs[-1]['frame_mean_ms']:.3f} ms, "
                     f"C++ {cpp.runs[-1]['frame_mean_ms']:.3f} ms")
        same = (work / "coin_run.png").read_bytes() == (work / "coin_run_cpp.png").read_bytes()
        progress("At 60 frames a second, 10 seconds each...")
        for side, exe in ((alankar, alk_exe), (cpp, cpp_exe)):
            side.steady, _ = play(exe, {"ALANKAR_GAME_FRAMES": STEADY, "ALANKAR_GAME_STATS": 1,
                                        "ALANKAR_GAME_INPUT": keys(STEADY)})
    return alankar, cpp, card, same


def report(alankar: Side, cpp: Side, card: str, same: bool, runs: int) -> str:
    ratio = alankar.best("frame_mean_ms") / cpp.best("frame_mean_ms")

    def row(name: str, a: float, c: float, unit: str = "ms") -> str:
        return f"| {name:<34} | {a:8.3f} {unit} | {c:8.3f} {unit} | {a / c:13.2f} |"
    lines = [
        f"Games speed test on {machine()}, {card}: Coin Run, 960 by 540, {FRAMES} frames uncapped (each standing "
        f"for 1/60 s, the same keys pressed at the same frames); the fastest of {runs} runs each.",
        "",
        "|                                    | Alankar     | C++ raylib  | Alankar / C++ |",
        "| ---                                | ---:        | ---:        | ---:          |",
        row("Frame, mean", alankar.best("frame_mean_ms"), cpp.best("frame_mean_ms")),
        row("Frame, 99th percentile", alankar.best("frame_p99_ms"), cpp.best("frame_p99_ms")),
        row("Work (the game's own steps), mean", alankar.best("work_mean_ms"), cpp.best("work_mean_ms")),
        row("Work, 99th percentile", alankar.best("work_p99_ms"), cpp.best("work_p99_ms")),
        f"| {'Frames a second, uncapped':<34} | {max(r['fps'] for r in alankar.runs):11.0f} | "
        f"{max(r['fps'] for r in cpp.runs):11.0f} | |",
        "",
        f"At 60 frames a second ({STEADY} frames): Alankar {alankar.steady['fps']:.2f} a second, the slowest frame "
        f"{alankar.steady['frame_max_ms']:.1f} ms, 99% of frames within {alankar.steady['frame_p99_ms']:.1f} ms; C++ "
        f"{cpp.steady['fps']:.2f} a second, the slowest {cpp.steady['frame_max_ms']:.1f} ms, 99% within "
        f"{cpp.steady['frame_p99_ms']:.1f} ms.",
        "",
        f"Frames: Alankar's take {ratio:.2f} times as long as C++'s "
        + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET
           else f"(the target is within {TARGET:.2f}: NOT met)."),
        "Both played exactly the same game (their last frames are the same picture, pixel for pixel)." if same else
        "PROBLEM: the last frames differ, so the two didn't play the same game the same way.",
    ]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    alankar, cpp, card, same = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(alankar, cpp, card, same, runs)
    print(text)
    if markdown:
        markdown.write_text("# Games speed test: Alankar and C++ raylib\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ratio = alankar.best("frame_mean_ms") / cpp.best("frame_mean_ms")
    return 0 if ratio <= TARGET and same and alankar.steady["fps"] >= 59 else 1

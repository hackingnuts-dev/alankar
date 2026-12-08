"""`alankar bench --media`: the media pillar's speed test. A video player written in Alankar (bench/video_player.alk)
against the same player in C++ (bench/video_player.cpp), FFmpeg and raylib called directly, built from the same
FFmpeg and raylib libraries.

The video: 10 seconds of full HD (1920 by 1080, 30 pictures a second, H.264 at 8 Mbit/s) with sound (AAC, 48,000
a second), made for the test with the pinned FFmpeg's own ffmpeg.exe (its OpenH264 encoder), shown in a 1280 by 720
window. Two measurements:

- Uncapped, each frame standing for 1/30 of a second: every frame decodes the next picture, converts it to RGBA,
  sends it to the graphics card and draws it, so the frames say how long all of that takes. The target: Alankar's
  frames within 10% of C++'s. Their last frames must be the same picture, pixel for pixel.
- At 60 frames a second, as a video is watched: how steady the frames are.

The runs alternate between the two, and the fastest run of each counts.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, machine, speed_test_about
from .bench_games import Side

SECONDS = 10
RATE = 30
FRAMES = SECONDS * RATE
STEADY = 60 * SECONDS + 30


def make_video(path: Path) -> None:
    from ..bridges.media import ffmpeg
    tool = ffmpeg() / "bin" / "ffmpeg.exe"
    done = subprocess.run([str(tool), "-v", "error", "-y", "-f", "lavfi", "-i",
                           f"testsrc2=size=1920x1080:rate={RATE}:duration={SECONDS}", "-f", "lavfi", "-i",
                           f"sine=frequency=440:sample_rate=48000:duration={SECONDS}", "-c:v", "libopenh264", "-b:v",
                           "8M", "-g", "60", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest",
                           str(path)], capture_output=True, text=True)
    if done.returncode != 0:
        raise BuildError(f"FFmpeg couldn't make the test video:\n{done.stderr}".strip())


@microsofts_objects
def build_cpp(exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.games import SYSTEM_LIBRARIES, raylib_library, raylib_source
    from ..bridges.media import ffmpeg, libraries, place_libraries
    cl, env = msvc_environment()
    folder = ffmpeg()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", f"/I{raylib_source()}",
                           f"/I{folder / 'include'}", str(BENCH_DIR / "video_player.cpp"), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}", "/link", str(raylib_library()), *SYSTEM_LIBRARIES,
                           *(str(folder / "lib" / f"{name}.lib") for name in libraries()), "user32.lib", "gdi32.lib",
                           "shell32.lib"], capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build video_player.cpp:\n{done.stdout}{done.stderr}".strip())
    place_libraries(exe)


def play(exe: Path, settings: dict) -> dict:
    env = dict(os.environ)
    env.update({"ALANKAR_GAME_HIDDEN": "1", **{name: str(value) for name, value in settings.items()}})
    done = subprocess.run([str(exe)], capture_output=True, text=True, env=env, cwd=exe.parent, timeout=600)
    if done.returncode != 0:
        raise RuntimeError(f"{exe.name} didn't work:\n{done.stdout}{done.stderr}".strip())
    for line in done.stderr.splitlines():
        if line.startswith("ALANKAR_GAME_STATS "):
            return json.loads(line.split(" ", 1)[1])
    raise RuntimeError(f"{exe.name} didn't say how long its frames took:\n{done.stderr}".strip())


def run(runs: int, progress=lambda message: None) -> tuple[Side, Side, bool]:
    from ..compiler import build
    alankar, cpp = Side(), Side()
    with bench_folder("media") as work:
        work = Path(work)
        progress(f"Making the test video ({SECONDS} seconds, 1920 by 1080, H.264, with sound)...")
        make_video(work / "video.mp4")
        progress("Building the C++ version against FFmpeg and raylib...")
        cpp_exe = work / "video_player_cpp.exe"
        build_cpp(cpp_exe)
        progress("Building the Alankar version...")
        program = work / "video_player.alk"
        shutil.copy(BENCH_DIR / "video_player.alk", program)
        alk_exe = build(program.read_text(encoding="utf-8"), work / "video_player.exe", optimise=3,
                        about=speed_test_about(), path=program,
                        for_this_computer=True).exe
        uncapped = {"ALANKAR_GAME_FRAMES": FRAMES, "ALANKAR_GAME_STEP": 1 / RATE, "ALANKAR_GAME_STATS": 1}
        play(alk_exe, {**uncapped, "ALANKAR_GAME_FRAMES": 30})  # (warmed up: files and the driver)
        play(cpp_exe, {**uncapped, "ALANKAR_GAME_FRAMES": 30})
        for i in range(runs):
            for side, exe in ((alankar, alk_exe), (cpp, cpp_exe)):
                side.runs.append(play(exe, {**uncapped, "ALANKAR_GAME_SCREENSHOT": work / f"{exe.stem}.png"}))
            progress(f"Run {i + 1} of {runs}: a frame takes Alankar {alankar.runs[-1]['frame_mean_ms']:.3f} ms, "
                     f"C++ {cpp.runs[-1]['frame_mean_ms']:.3f} ms")
        same = (work / "video_player.png").read_bytes() == (work / "video_player_cpp.png").read_bytes()
        progress(f"At 60 frames a second, {SECONDS} seconds each...")
        for side, exe in ((alankar, alk_exe), (cpp, cpp_exe)):
            side.steady = play(exe, {"ALANKAR_GAME_FRAMES": STEADY, "ALANKAR_GAME_STATS": 1})
    return alankar, cpp, same


def report(alankar: Side, cpp: Side, same: bool, runs: int) -> str:
    ratio = alankar.best("frame_mean_ms") / cpp.best("frame_mean_ms")

    def row(name: str, a: float, c: float) -> str:
        return f"| {name:<38} | {a:8.3f} ms | {c:8.3f} ms | {a / c:13.2f} |"
    lines = [
        f"Media speed test on {machine()}: a video player, {SECONDS} seconds of 1920 by 1080 H.264 ({RATE} pictures "
        f"a second, 8 Mbit/s) with AAC sound, shown in a 1280 by 720 window; {FRAMES} frames uncapped, each standing "
        f"for 1/{RATE} s (so each decodes, converts and shows the next picture); the fastest of {runs} runs each.",
        "",
        "|                                        | Alankar     | C++ FFmpeg  | Alankar / C++ |",
        "| ---                                    | ---:        | ---:        | ---:          |",
        row("Frame, mean", alankar.best("frame_mean_ms"), cpp.best("frame_mean_ms")),
        row("Frame, 99th percentile", alankar.best("frame_p99_ms"), cpp.best("frame_p99_ms")),
        row("Work (decoding, converting, drawing)", alankar.best("work_mean_ms"), cpp.best("work_mean_ms")),
        row("Work, 99th percentile", alankar.best("work_p99_ms"), cpp.best("work_p99_ms")),
        f"| {'Pictures a second, uncapped':<38} | {max(r['fps'] for r in alankar.runs):11.0f} | "
        f"{max(r['fps'] for r in cpp.runs):11.0f} | |",
        "",
        f"At 60 frames a second ({STEADY} frames, the whole video): Alankar {alankar.steady['fps']:.2f} a second, the "
        f"slowest frame {alankar.steady['frame_max_ms']:.1f} ms, 99% of frames within "
        f"{alankar.steady['frame_p99_ms']:.1f} ms; C++ {cpp.steady['fps']:.2f} a second, the slowest "
        f"{cpp.steady['frame_max_ms']:.1f} ms, 99% within {cpp.steady['frame_p99_ms']:.1f} ms.",
        "",
        f"Frames: Alankar's take {ratio:.2f} times as long as C++'s "
        + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET
           else f"(the target is within {TARGET:.2f}: NOT met)."),
        "Both showed exactly the same last picture, pixel for pixel." if same else
        "PROBLEM: the last frames differ, so the two didn't play the video the same way.",
    ]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    alankar, cpp, same = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(alankar, cpp, same, runs)
    print(text)
    if markdown:
        markdown.write_text("# Media speed test: Alankar and C++ FFmpeg\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ratio = alankar.best("frame_mean_ms") / cpp.best("frame_mean_ms")
    return 0 if ratio <= TARGET and same and alankar.steady["fps"] >= 59 else 1

"""`alankar bench --ai`: the AI pillar's speed test. The handwritten-digit reader is trained for 5 rounds on the
graphics card by bench/train_digits.alk (through Alankar's LibTorch bridge) and by bench/train_digits.cpp (the
same network, trained the same way, in C++ with LibTorch directly), and the training is timed.

Each program times its own training, from the first batch until the graphics card has finished the last, so
starting the program, waking the card and loading the digits aren't counted (they are shown too, as the whole
run). The runs alternate between the two, and the fastest of each counts. The target: within 10% of C++.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from .bench import BENCH_DIR, TARGET, bench_folder, machine, speed_test_about

ROUNDS = 5


@dataclass
class Side:
    training: list[float] = field(default_factory=list)   # seconds, as the program measured it
    whole: list[float] = field(default_factory=list)      # seconds, from starting it to its finishing
    accuracy: float = 0.0


def _run(command: list[str], env: dict) -> tuple[float, float, float]:
    started = time.perf_counter()
    done = subprocess.run(command, capture_output=True, text=True, env=env, timeout=900)
    whole = time.perf_counter() - started
    if done.returncode != 0:
        raise RuntimeError(f"{Path(command[0]).name} didn't work:\n{done.stdout}{done.stderr}".strip())
    said = dict(line.split(": ", 1) for line in done.stdout.splitlines() if ": " in line)
    return float(said["training seconds"]), whole, float(said["accuracy"])


def run(runs: int, progress=lambda message: None) -> tuple[Side, Side, str]:
    from ..bridges.torch import build_tool, libtorch, run_tool
    from ..compiler import build, read_source
    from .install import mnist_folder

    progress("Building the C++ version against LibTorch...")
    cpp_exe = build_tool(BENCH_DIR / "train_digits.cpp")
    device = run_tool(build_tool(Path(__file__).resolve().parents[1] / "bridges" / "torch" / "gpu_check.cpp"))
    card = dict(line.split("=", 1) for line in device.splitlines() if "=" in line).get("device", "the processor")
    alankar, cpp = Side(), Side()
    with bench_folder("ai") as work:
        progress("Building the Alankar version...")
        source = BENCH_DIR / "train_digits.alk"
        alk_exe = build(read_source(source), Path(work) / "train_digits.exe", optimise=3,
                        about=speed_test_about(), path=source).exe
        env = dict(os.environ)
        env["PATH"] = os.pathsep.join([str(libtorch() / "lib"), env.get("PATH", "")])  # (for the C++ one)
        for i in range(runs):
            for side, command in ((alankar, [str(alk_exe)]), (cpp, [str(cpp_exe), str(mnist_folder())])):
                training, whole, accuracy = _run(command, env)
                side.training.append(training)
                side.whole.append(whole)
                side.accuracy = accuracy
            progress(f"Run {i + 1} of {runs}: Alankar {alankar.training[-1]:.3f} s, C++ {cpp.training[-1]:.3f} s")
    return alankar, cpp, card


def report(alankar: Side, cpp: Side, card: str, runs: int) -> str:
    ratio = min(alankar.training) / min(cpp.training)
    whole = min(alankar.whole) / min(cpp.whole)
    lines = [
        f"AI speed test on {machine()}, {card}: the handwritten-digit reader (784, 128 and 10), "
        f"{ROUNDS} rounds of 60,000 digits, 64 at a time; the fastest of {runs} runs each.",
        "",
        "|                        | Alankar   | C++ LibTorch | Alankar / C++ |",
        "| ---                    | ---:      | ---:         | ---:          |",
        f"| Training               | {min(alankar.training):7.3f} s | {min(cpp.training):10.3f} s | {ratio:13.2f} |",
        f"| The whole run          | {min(alankar.whole):7.3f} s | {min(cpp.whole):10.3f} s | {whole:13.2f} |",
        f"| Accuracy (10,000 digits it never saw) | {alankar.accuracy:.2f}% | {cpp.accuracy:.2f}% | |",
        "",
        f"Training: Alankar takes {ratio:.2f} times as long as C++ "
        + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET
           else f"(the target is within {TARGET:.2f}: NOT met)."),
        "Both trained exactly the same network (the same accuracy, from the same starting weights)."
        if alankar.accuracy == cpp.accuracy else
        "PROBLEM: the accuracies differ, so the two didn't train the same network the same way.",
    ]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    alankar, cpp, card = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(alankar, cpp, card, runs)
    print(text)
    if markdown:
        markdown.write_text("# AI speed test: Alankar and C++ LibTorch\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    return 0 if min(alankar.training) / min(cpp.training) <= TARGET and alankar.accuracy == cpp.accuracy else 1

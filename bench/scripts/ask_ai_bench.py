"""Ask AI with a model on this computer, on five fixed requests: how long each takes, how many tries, the mistakes
left, and whether the program it wrote gives the right answer.

    .venv/Scripts/python bench/scripts/ask_ai_bench.py lmstudio MODEL [--guide short|full] [--no-run]
    .venv/Scripts/python bench/scripts/ask_ai_bench.py ollama MODEL ...

Only Ollama and LM Studio: models on this computer, free, and nothing is sent out. Claude and OpenRouter are refused
here, so this script can never make a paid call.

It asks exactly as Studio does ('alankar ask-ai write', the same guide, tries and checks). For LM Studio the model
must already be loaded, with a context length of at least 32768: one LM Studio loads by itself gets 8192, which is
too small, and the time taken would include loading it. Load it in LM Studio first; the context it has is printed.

Then, unless --no-run, it runs each clean program, in a folder of its own under bench/scripts/out/ask-ai/, with the
answers typed in that the request needs, and checks what it shows. Running is why you start this script yourself:
the programs are written by the AI, and Studio itself never runs one until Run is pressed.

The report goes to bench/scripts/out/ask-ai/MODEL-GUIDE-COMMIT.txt (Git ignores it), and is printed: the commit and
time first, then one row per request and the totals. Each request has 5 tries for a local model, each try up to
600 s, so a slow model may take most of an hour.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out" / "ask-ai"
PYTHON = sys.executable
ASK_SECONDS = 5 * 600 + 120     # (5 tries of up to 600 s each, and the checks)
RUN_SECONDS = 120

# The five requests: what is typed into Ask AI, what is typed into the program when it asks, and the words its
# output must contain (every one) to count as right.
REQUESTS = (
    ("sum", "Add up the whole numbers from 1 to 100 and show the total.", "", ("5050",)),
    ("times", "Show the times table for 7, from 7 times 1 to 7 times 10.", "", ("7", "49", "70")),
    ("average", "Ask for three marks and show their average with 2 decimal places.", "70\n80\n95\n", ("81.67",)),
    ("sorted", "Keep a list of the fruits pear, apple, mango, kiwi and fig, sort them alphabetically and show each "
               "one on its own line.", "", ("apple", "fig", "kiwi", "mango", "pear")),
    ("primes", "Teach a sentence that tells whether a number is prime, and use it to show the primes below 30.", "",
     ("2", "3", "5", "7", "11", "13", "17", "19", "23", "29")),
)


def commit() -> str:
    done = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=REPO, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    changed = subprocess.run(["git", "status", "--short", "--untracked-files=no"], cwd=REPO, capture_output=True,
                             text=True, stdin=subprocess.DEVNULL).stdout.strip().splitlines()
    return f"{done.stdout.strip()} (changed tracked files: {len(changed)})"


def lm_studio_context(model: str) -> int | None:
    """The context length the model is loaded with in LM Studio, or None if it isn't loaded."""
    with urllib.request.urlopen("http://127.0.0.1:1234/api/v0/models", timeout=10) as answer:
        for found in json.load(answer)["data"]:
            if found["id"] == model and found.get("state") == "loaded":
                return found.get("loaded_context_length")
    return None


def ask(provider: str, model: str, request: str, folder: Path) -> dict:
    """One request, through 'alankar ask-ai write': its time, exit code, tries, mistakes and the program."""
    (folder / "request.txt").write_text(request, encoding="utf-8")
    program = folder / "program.alk"
    program.unlink(missing_ok=True)
    start = time.perf_counter()
    try:
        done = subprocess.run([PYTHON, "-E", "-s", "-X", "utf8", "-m", "alankar", "ask-ai", "write", provider, model,
                               str(folder / "request.txt"), str(program)], cwd=REPO, capture_output=True,
                              text=True, encoding="utf-8", timeout=ASK_SECONDS, stdin=subprocess.DEVNULL)
        said, code = done.stdout + done.stderr, done.returncode
    except subprocess.TimeoutExpired:
        said, code = f"(no answer within {ASK_SECONDS} s)", "timeout"
    seconds = time.perf_counter() - start
    (folder / "said.txt").write_text(said, encoding="utf-8")
    tries = 1 + len(re.findall(r"to fix \d+ mistake|to label what", said))
    left = re.search(r"(\d+) mistakes? (?:is|are) left", said)
    return {"seconds": seconds, "exit": code, "tries": tries, "mistakes": int(left.group(1)) if left else 0,
            "said": said, "program": program.read_text(encoding="utf-8") if program.exists() else ""}


def run(folder: Path, typed: str, wanted: tuple[str, ...]) -> tuple[str, str]:
    """Runs the program in its own folder, typing the answers in: 'right', 'wrong' or why it didn't finish."""
    try:
        done = subprocess.run([PYTHON, "-m", "alankar", "run", "program.alk"], cwd=folder, input=typed,
                              capture_output=True, text=True, encoding="utf-8", timeout=RUN_SECONDS)
    except subprocess.TimeoutExpired:
        return "didn't finish", ""
    shown = done.stdout
    (folder / "shown.txt").write_text(shown + done.stderr, encoding="utf-8")
    if done.returncode != 0:
        return f"stopped (exit {done.returncode})", shown
    words = set(re.findall(r"[A-Za-z]+|\d+(?:\.\d+)?", shown))
    return ("right" if all(w in words for w in wanted) else "wrong"), shown


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("provider", choices=("lmstudio", "ollama"))
    parser.add_argument("model")
    parser.add_argument("--guide", choices=("short", "full"), default="short")
    parser.add_argument("--no-run", action="store_true", help="only ask and check; run none of the programs")
    args = parser.parse_args()

    context = None
    if args.provider == "lmstudio":
        try:
            context = lm_studio_context(args.model)
        except OSError as problem:
            print(f"LM Studio's server isn't answering on port 1234 ({problem}). Start it, load the model, "
                  "and try again.")
            return 1
        if not context:
            print(f"{args.model} isn't loaded in LM Studio. Load it there with a context length of at least "
                  "32768, then try again.")
            return 1
        if context < 32768:
            print(f"{args.model} is loaded with a context of {context}: load it again with at least 32768.")
            return 1
    os.environ["ALANKAR_AI_GUIDE"] = args.guide
    os.environ.pop("ALANKAR_AI_TEST_URL", None)

    at = commit()
    name = re.sub(r"[^A-Za-z0-9.-]+", "-", args.model).strip("-")
    OUT.mkdir(parents=True, exist_ok=True)
    report = OUT / f"{name}-{args.guide}-{at.split()[0]}.txt"
    lines = [f"commit: {at}",
             f"started: {datetime.now():%Y-%m-%d %H:%M:%S}",
             f"provider: {args.provider}; model: {args.model}; guide: {args.guide}"
             + (f"; loaded context: {context}" if context else ""),
             f"programs run: {'no (--no-run)' if args.no_run else 'yes, each in its own folder'}", "",
             "| request | seconds | tries | exit | mistakes left | result |", "| --- | --- | --- | --- | --- | --- |"]
    for line in lines:
        print(line, flush=True)
    total_seconds, clean, right = 0.0, 0, 0
    for key, request, typed, wanted in REQUESTS:
        folder = OUT / f"{name}-{args.guide}" / key
        folder.mkdir(parents=True, exist_ok=True)
        got = ask(args.provider, args.model, request, folder)
        total_seconds += got["seconds"]
        if got["exit"] == 0:
            clean += 1
            result, _shown = ("not run", "") if args.no_run else run(folder, typed, wanted)
            right += result == "right"
        elif got["exit"] == 2:
            result = "has mistakes: not run"
        else:
            result = "no program: " + (got["said"].strip().splitlines() or ["?"])[-1][:80]
        row = (f"| {key} | {got['seconds']:.0f} | {got['tries']} | {got['exit']} | {got['mistakes']} | {result} |")
        lines.append(row)
        print(row, flush=True)
    summary = [f"", f"total: {total_seconds:.0f} s; clean programs: {clean} of {len(REQUESTS)}"
               + ("" if args.no_run else f"; right answers: {right} of {len(REQUESTS)}"),
               f"finished: {datetime.now():%Y-%m-%d %H:%M:%S}"]
    for line in summary:
        print(line)
    report.write_text("\n".join(lines + summary) + "\n", encoding="utf-8")
    print(f"report: {report.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

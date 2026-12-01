"""Very long programs: checked, built and run in reasonable time."""

import subprocess
import time
from pathlib import Path

from alankar.compiler import analyse, build, check_source


def _run(source: str, tmp_path: Path) -> str:
    exe = build(source, tmp_path / "p.exe").exe
    run = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path)
    assert run.returncode == 0, run.stderr.decode("utf-8", "replace")
    return run.stdout.decode("utf-8").replace("\r\n", "\n")


def test_a_very_long_program(tmp_path):
    # 13,500 lines: names, ifs, a loop and 500 taught sentences, all checked, built and run
    lines = []
    for i in range(500):
        lines += [f"to step{i} a number:", f"    give back number plus {i}", ""]
    for i in range(4000):
        lines += [f"v{i} is step{i % 500} {i}", f"if v{i} is more than {2 * i}:", f"    show v{i}"]
    lines += ["total is 0", "for each n from 1 to 1000:", "    add n to total", "show total"]
    start = time.perf_counter()
    shown = _run("\n".join(lines) + "\n", tmp_path).splitlines()
    expected = [str(i + i % 500) for i in range(4000) if i + i % 500 > 2 * i]
    assert shown == expected + ["500500"]
    assert time.perf_counter() - start < 60  # (it took 75 seconds: the checker read it again 1,000 times)


def test_many_taught_sentences_are_read_and_checked_quickly():
    lines = []
    for i in range(500):
        lines += [f"to step{i} a number:", f"    give back number plus {i}", ""]
    lines += [f"show step{i % 500} {i}" for i in range(3000)]
    start = time.perf_counter()
    assert analyse("\n".join(lines) + "\n").problems == []
    assert time.perf_counter() - start < 15  # (it was about 50 seconds)


def test_a_sentence_that_uses_itself_still_learns_its_answer(tmp_path):
    # its answer is a decimal, learned after its first use of itself guessed a whole number
    source = ("to halve a number:\n    if number is less than 1:\n        give back 0.5\n"
              "    give back halve (number minus 1)\n\nshow halve 3\n")
    check_source(source)
    assert _run(source, tmp_path) == "0.5\n"

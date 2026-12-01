"""Sorting with the comparison built in: every kind of item, both directions, and equal items keep their order."""

import random
import subprocess

from alankar.compiler import build


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=60).stdout.decode().splitlines()


def test_long_lists_of_every_kind_come_out_in_order(tmp_path):
    chance = random.Random(1)
    numbers = [chance.randint(-1000, 1000) for _ in range(500)]
    words = [chance.choice(["pear", "Apple", "apple", "fig", "Date", "kiwi"]) + str(i % 7) for i in range(300)]
    written = ", ".join(f"minus {-n}" if n < 0 else str(n) for n in numbers)
    source = (f"numbers is a list of {written}\n"
              f"words is a list of {', '.join(chr(34) + w + chr(34) for w in words)}\n"
              "show numbers sorted from smallest to largest\nshow numbers sorted from largest to smallest\n"
              "decimals is a list of 2.5, minus 1.25, 0.5, 2.5\nshow decimals sorted\nshow words sorted\n")
    shown = _run(source, tmp_path)
    assert shown[0] == ", ".join(map(str, sorted(numbers)))
    assert shown[1] == ", ".join(map(str, sorted(numbers, reverse=True)))
    assert shown[2] == "-1.25, 0.5, 2.5, 2.5"
    assert shown[3].split(", ") == sorted(words, key=lambda w: (w.lower(), w))


def test_records_with_the_same_key_keep_their_order(tmp_path):
    people = [("Asha", 30), ("Ravi", 25), ("Dev", 30), ("Mina", 25), ("Om", 40)] * 10
    source = "people is an empty list\n" + "".join(
        f'add a person with name "{n}{i}" and age {a} to the end of people\n' for i, (n, a) in enumerate(people)) + \
        "for each p in every person in people, sorted by age:\n    show p's name\n"
    expected = [f"{n}{i}" for i, (n, a) in sorted(enumerate(people), key=lambda x: x[1][1])]
    assert _run(source, tmp_path) == expected

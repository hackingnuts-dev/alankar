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


CHECK_SORTED = """to check a list:
    sorted_up is list sorted
    sorted_down is list sorted from largest to smallest
    in_order is yes
    for each i from 2 to the length of sorted_up:
        j is i minus 1
        if item i of sorted_up is less than item j of sorted_up:
            in_order is no
        if item i of sorted_down is more than item j of sorted_down:
            in_order is no
    give back in_order and (the sum of sorted_up) is (the sum of list) and (the sum of sorted_down) is (the sum of list)

"""


def test_pdqsort_on_the_inputs_that_trouble_quicksorts(tmp_path):
    n = 200000
    inputs = {
        "random": "seed is the remainder of (seed times 1103515245 plus 12345) divided by 2147483648\n    add seed",
        "sorted": "add i", "reversed": "add n minus i", "all_equal": "add 7",
        "few_values": "seed is the remainder of (seed times 1103515245 plus 12345) divided by 2147483648\n"
                      "    add the remainder of seed divided by 4",
        "organ_pipe": "add i if i is at most n divided by 2, otherwise n minus i",
        "nearly_sorted": "add i if the remainder of i divided by 500 is not 0, otherwise n minus i",
    }
    lines = [f"n is {n}", "seed is 1"]
    for name, adding in inputs.items():
        lines += [f"{name} is an empty list", "for each i from 1 to n:", f"    {adding} to the end of {name}",
                  f"show check {name}"]
    shown = _run(CHECK_SORTED + "\n".join(lines) + "\n", tmp_path)
    assert shown == ["yes"] * len(inputs)


def test_pdqsort_on_text_and_decimals(tmp_path):
    chance = random.Random(4)
    words = ["".join(chance.choice("abcdeABC") for _ in range(chance.randint(1, 6))) for _ in range(3000)]
    decimals = [round(chance.uniform(-100, 100), 3) for _ in range(3000)]
    source = (f"words is a list of {', '.join(chr(34) + w + chr(34) for w in words)}\nshow words sorted\n"
              f"decimals is a list of {', '.join(f'minus {-d}' if d < 0 else str(d) for d in decimals)}\n"
              "show decimals sorted from largest to smallest\n")
    shown = _run(source, tmp_path)
    assert shown[0].split(", ") == sorted(words, key=lambda w: (w.lower(), w))
    assert [float(x) for x in shown[1].split(", ")] == sorted(decimals, reverse=True)

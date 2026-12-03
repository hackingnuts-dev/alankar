"""Text built up a piece at a time: 'lines is lines joined with ...' in a loop is built in a text builder (no copy
of what is there already each time round), a list written as text or JSON too; the answers are the same as
joining each time."""

import subprocess

from alankar.compiler import build


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=30)
    return done.stdout.decode().splitlines()


def test_text_built_in_a_loop(tmp_path):
    source = """lines is "start"
copy is lines
for each n in a list of 1, 2, 3:
    lines is lines joined with ", " joined with n
show lines
show copy
total is ""
repeat 3 times:
    total is total joined with "ab"
    total is total joined with "c"
show total
seen is ""
for each n in a list of 1, 2:
    seen is seen joined with n
    show seen
show seen
x is ""
for each t in a list of "1", "two", "3":
    try to x is x joined with (the number in t) joined with ";"; if that fails:
        show "failed at " joined with t
show x
long is ""
for each n from 1 to 3000:
    long is long joined with "x"
show the length of long
"""
    assert _run(source, tmp_path) == ["start, 1, 2, 3", "start", "abcabcabc", "1", "12", "12", "failed at two",
                                      "1;3;", "3000"]


def test_text_built_in_a_loop_that_stops_part_way(tmp_path):
    source = """words is ""
for each n from 1 to 10:
    if n is 4:
        stop
    words is words joined with n
show words
before is "a"
kept is before
while the length of kept is less than 3:
    kept is kept joined with "b"
show before joined with " " joined with kept
"""
    assert _run(source, tmp_path) == ["123", "a abb"]


def test_lists_written_as_text_and_json(tmp_path):
    source = """scores is a list of 1, 2, 3
show scores
show scores as JSON
people is a list of (a person with name "A" joined with a quote mark and age 1), (a person with name "B" and age 2)
show people as JSON
show a table of "pen" to 15, "book" to 120
show (a table of "pen" to 15, "book" to 120) as JSON
many is a list of 0
for each n from 1 to 499:
    add n times 2 to the end of many
show the length of (many as JSON)
show (a list of (a list of 1, 2), (a list of 3))
"""
    out = _run(source, tmp_path)
    assert out[:2] == ["1, 2, 3", "[1, 2, 3]"]
    assert out[3:5] == ["pen: 15, book: 120", '{"pen": 15, "book": 120}']
    assert out[5] == str(len("[" + ", ".join(str(n * 2) for n in range(0, 500)) + "]"))
    assert out[6] == "(1, 2), (3)"

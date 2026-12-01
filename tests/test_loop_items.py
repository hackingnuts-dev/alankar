"""'for each': the name is the list's own item, whatever kind of item it is. Giving it a new value changes the list."""

import subprocess

import pytest

from alankar.compiler import build, check_source
from alankar.errors import AlankarError


def _run(source, tmp_path):
    exe = build(source, tmp_path / "p.exe").exe
    run = subprocess.run([str(exe)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr.decode()
    return run.stdout.decode().replace("\r\n", "\n")


def test_giving_the_name_a_new_value_changes_the_list(tmp_path):
    source = """nums is a list of 1, 2, 3
for each n in nums:
    change n to n times 10
show nums
words is a list of "a", "b"
for each w in words:
    w is w in capitals
show words
flags is a list of yes, no
for each f in flags:
    change f to not f
show flags
grid is a list of (a list of 1, 2), (a list of 3, 4)
for each row in grid:
    for each x in row:
        add 100 to x
show grid
ds is a list of 1.5, 2.5
for each d in ds:
    change d to 1
show ds
ps is a list of a point with x 1, a point with x 2
for each p in ps:
    change p to a point with x 9
    change p's x to p's x plus 1
show ps
for each n in nums sorted:
    change n to 0
show nums
"""
    assert _run(source, tmp_path) == ("10, 20, 30\nA, B\nno, yes\n(101, 102), (103, 104)\n1, 1\n"
                                      "a point with x 10\na point with x 10\n10, 20, 30\n")


def test_the_same_rule_side_by_side(tmp_path):
    source = "nums is a list of 1, 2, 3, 4, 5, 6, 7, 8\nfor each n in nums, at the same time:\n" \
             "    change n to n times n\nshow nums\n"
    assert _run(source, tmp_path) == "1, 4, 9, 16, 25, 36, 49, 64\n"


@pytest.mark.parametrize("source, what", [
    ('prices is a table of "pen" to 15\nfor each k in prices:\n    k is "x"\n', "a key of the table"),
    ("to count up to a limit:\n    n is 1\n    while n is at most limit:\n        give each n\n        add 1 to n\n\n"
     "for each c in count up to 3:\n    add 1 to c\n", "one of the sentence's answers"),
])
def test_no_item_to_change(source, what):
    with pytest.raises(AlankarError, match=f"it is {what}, not an item of a list"):
        check_source(source)

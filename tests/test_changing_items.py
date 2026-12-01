"""Changing items inside lists: 'change item 2 of numbers to 5', and fields of each item in 'for each'."""

import subprocess

from alankar.compiler import build


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30)


def test_change_an_item_and_a_field_of_an_item(tmp_path):
    source = ('numbers is a list of 1, 2, 3\nchange item 2 of numbers to 5\nshow numbers\n'
              'decimals is a list of 1.5, 2.5\nset item 1 of decimals to 4\nshow decimals\n'
              'p is a body with x 1.5 and vx 2.0\nplanets is a list of p, p\n'
              'change item 2 of planets\'s x to 9.5\nshow item 2 of planets\'s x\nshow item 1 of planets\'s x\n'
              'team is a squad with scores (a list of 1, 2)\nchange item 1 of team\'s scores to 7\n'
              'show team\'s scores\n')
    assert _run(source, tmp_path).stdout.decode().splitlines() == ["1, 5, 3", "4, 2.5", "9.5", "1.5", "7, 2"]


def test_changing_the_item_in_for_each_changes_the_list(tmp_path):
    source = ('p is a body with x 1.5 and vx 2.0\nplanets is a list of p, p\nfor each planet in planets:\n'
              '    change planet\'s vx to planet\'s vx times 10\nshow planets\nshow p\n'
              'copy is item 1 of planets\nchange copy\'s x to 0\nshow item 1 of planets\'s x\n')
    assert _run(source, tmp_path).stdout.decode().splitlines() == [
        "a body with x 1.5 and vx 20", "a body with x 1.5 and vx 20", "a body with x 1.5 and vx 2", "1.5"]


def test_an_item_that_is_not_there_stops_with_a_message(tmp_path):
    result = _run("numbers is a list of 1, 2\nchange item 9 of numbers to 1\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == ("Line 2: 'change item 9 of numbers to 1'. There is no item 9 to change: "
                                              "the list has 2 items. Check the length first, with 'the length of'.")

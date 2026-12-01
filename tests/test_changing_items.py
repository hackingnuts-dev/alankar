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


def test_the_same_rule_for_lists_inside_lists(tmp_path):
    source = ('grid is a list of (a list of 1, 2), (a list of 3, 4)\n'
              'for each row in grid:\n    change item 1 of row to 0\n    add 9 to the end of row\nshow grid\n'
              'copy is item 1 of grid\nchange item 2 of copy to 7\nshow item 1 of grid\n')
    assert _run(source, tmp_path).stdout.decode().splitlines() == ["(0, 2, 9), (0, 4, 9)", "0, 2, 9"]


def test_lists_made_from_other_lists_are_their_own(tmp_path):
    source = ('p is a body with x 1\nbodies is a list of p, p\n'
              'kept is every body in bodies whose x is 1\nchange item 1 of kept\'s x to 5\n'
              'grid is a list of (a list of 1), (a list of 2)\nrows is a list of row for each row in grid\n'
              'change item 1 of item 1 of rows to 8\nshow item 1 of bodies\'s x\nshow grid\n')
    assert _run(source, tmp_path).stdout.decode().splitlines() == ["1", "(1), (2)"]

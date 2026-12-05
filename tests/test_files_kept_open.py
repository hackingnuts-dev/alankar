"""Adding to a file many times keeps it open behind the scenes; nothing a program can see changes."""

import subprocess
import sys

from alankar.compiler import build


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path)


def test_reading_in_between_sees_every_line_added_so_far(tmp_path):
    source = ('write "first" to the file log.txt\nfor each n from 1 to 3:\n    add n to the end of the file log.txt\n'
              'read the file log.txt and call it text\nshow the length of split text by lines\n'
              'add "last" to the end of the file log.txt\nshow the file log.txt exists\n'
              'read the file log.txt and call it text\nshow split text by lines\n')
    assert _run(source, tmp_path).stdout.decode().splitlines() == ["4", "yes", "first, 1, 2, 3, last"]


def test_two_files_in_turn_and_a_replaced_one(tmp_path):
    source = ('for each n from 1 to 3:\n    add n to the end of the file a.txt\n'
              '    add n times 10 to the end of the file b.txt\n'
              'write "fresh" to the file a.txt\nadd "more" to the end of the file a.txt\n')
    _run(source, tmp_path)
    assert (tmp_path / "a.txt").read_text().splitlines() == ["fresh", "more"]
    assert (tmp_path / "b.txt").read_text().splitlines() == ["10", "20", "30"]


def test_everything_is_written_when_the_program_ends_or_stops(tmp_path):
    _run('do this 50000 times:\n    add "x" to the end of the file many.txt\n', tmp_path)
    assert (tmp_path / "many.txt").read_text().count("x") == 50000
    result = _run('add "kept" to the end of the file stop.txt\nshow the number in "oops"\n', tmp_path)
    assert result.returncode == 1 and (tmp_path / "stop.txt").read_text() == "kept\n"


SHOW_FILE = "cat" if sys.platform.startswith("linux") else "type"  # (sh's, or cmd's)


def test_another_program_and_delete_see_the_lines(tmp_path):
    source = ('add "hello" to the end of the file out.txt\n'
              f'run the program "{SHOW_FILE} out.txt" and call it printed\nshow printed\n'
              'delete the file out.txt\nshow the file out.txt exists\n')
    assert _run(source, tmp_path).stdout.decode().split() == ["hello", "no"]

"""Alankar's own output, memory and file routines (runtime/output.py, runtime/files.py)."""

import subprocess

from alankar.compiler import build


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path)


def test_output_bigger_than_the_buffer_comes_out_whole_and_in_order(tmp_path):
    result = _run('for each n from 1 to 50000:\n    show n\nshow the number in "x"\n', tmp_path)
    shown = result.stdout.decode().split()
    assert shown == [str(n) for n in range(1, 50001)]
    assert result.stderr.decode().strip().endswith('"x" isn\'t a number.')


def test_long_lines_and_names_in_other_languages(tmp_path):
    source = ('long is "x"\ndo this 17 times:\n    long is long joined with long\n'
              'add long to the end of the file \"नमस्ते.txt\"\nadd "end" to the end of the file \"नमस्ते.txt\"\n'
              'read the file \"नमस्ते.txt\" and call it text\nshow the length of text\n')
    assert _run(source, tmp_path).stdout.decode().strip() == str(2 ** 17 + 1 + 3)
    assert (tmp_path / "नमस्ते.txt").read_text().splitlines()[1] == "end"


def test_lists_that_grow_past_the_large_size_keep_their_items(tmp_path):
    source = ("numbers is an empty list\nfor each n from 1 to 100000:\n    add n to the end of numbers\n"
              "words is an empty list\nfor each n from 1 to 20000:\n    add \"w\" joined with n to the end of words\n"
              "show the sum of numbers\nshow item 20000 of words\nshow the length of words\n")
    assert _run(source, tmp_path).stdout.decode().split() == ["5000050000", "w20000", "20000"]

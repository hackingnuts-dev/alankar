"""Position checks left out where they can't fail (alankar/translator/checks.py), and nothing else changes."""

import subprocess
from collections import Counter

from alankar.backend import build_module, compile_to_object
from alankar.compiler import build, check_source
from alankar.translator import translate


def _instructions(source):
    return Counter(type(i).__name__ for i in translate(check_source(source)).instructions)


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30)


def test_a_loop_over_the_length_of_a_list_has_no_checks_and_no_second_copy():
    found = _instructions("numbers is a list of 1, 2, 3\ntotal is 0\nfor each i from 1 to the length of numbers:\n"
                          "    add item i of numbers to total\n    change item i of numbers to 0\n")
    assert found["DataGet"] == 1 and found["DataPut"] == 1
    assert found["ListItem"] == 0 and found["ListPut"] == 0


def test_a_loop_that_changes_the_list_s_length_keeps_its_checks():
    found = _instructions("numbers is a list of 1, 2, 3\nfor each i from 1 to the length of numbers:\n"
                          "    show item i of numbers\n    add 4 to the end of numbers\n")
    assert found["DataGet"] == 0 and found["ListItem"] == 1


def test_when_the_checks_before_the_loop_fail_the_checked_copy_stops_at_the_same_moment(tmp_path):
    source = ("numbers is a list of 10, 20, 30, 40\nfor each i from 2 to 5:\n    show item i of numbers\n"
              "grid is a list of (a list of 1, 2), (a list of 3, 4)\nfor each r from 1 to 2:\n"
              "    for each c from 1 to 2:\n        change item c of item r of grid to item c of item r of grid plus 100\n")
    result = _run(source, tmp_path)
    assert result.stdout.decode().split() == ["20", "30", "40"]
    assert result.stderr.decode().strip() == ("Line 3: 'show item i of numbers'. There is no item 5: the list has 4 "
                                              "items. Check the length first, with 'the length of'.")
    fine = _run(source.replace("from 2 to 5", "from 2 to 4"), tmp_path)
    assert fine.stdout.decode().split() == ["20", "30", "40"] and fine.returncode == 0


def test_the_benchmark_s_row_by_row_matrix_loop_becomes_vector_instructions():
    from alankar.compiler import read_source
    from alankar.tools.bench import BENCH_DIR
    source = read_source(BENCH_DIR / "multiply_matrices.alk")
    _, optimised = compile_to_object(build_module(translate(check_source(source))), 3)
    assert "<2 x double>" in optimised  # two decimals at once


def test_decimals_may_be_fused_except_in_strict_mode():
    from alankar.backend.llvm_backend import compile_to_object
    source = "x is 1.5\ny is 2.5\nshow x times y plus x\n"
    _, normal = compile_to_object(build_module(translate(check_source(source))), 0)
    _, strict = compile_to_object(build_module(translate(check_source("use strict mode\n" + source))), 0)
    assert "fmul contract" in normal and "fadd contract" in normal
    assert "contract" not in strict

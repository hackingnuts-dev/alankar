"""'run these machine instructions:': x86-64 instructions written in a program."""

import subprocess

import pytest

from alankar.compiler import analyse, build
from alankar.errors import AlankarError


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30).stdout.decode().split()


def test_names_go_in_and_come_back_through_registers(tmp_path):
    source = ("total is 20\nother is 3\nrun these machine instructions:\n    mov rax, {total}\n"
              "    imul rax, {other}\n    add rax, 2\n    mov {total}, rax\n    xor ecx, ecx\nshow total\nshow other\n")
    assert _run(source, tmp_path) == ["62", "3"]


def test_labels_and_loops_even_when_used_from_a_taught_sentence_twice(tmp_path):
    source = ("to count down a number:\n    n is number\n    steps is 0\n    run these machine instructions:\n"
              "        again:\n        inc {steps}\n        dec {n}\n        jnz again\n    give back steps\n\n"
              "show count down 3\nshow count down 7\n")
    assert _run(source, tmp_path) == ["3", "7"]


def test_a_wrong_instruction_is_a_mistake_on_its_own_line(tmp_path):
    source = "run these machine instructions:\n    nop\n    frobnicate rax\n"
    with pytest.raises(AlankarError) as mistake:
        build(source, tmp_path / "program.exe")
    assert str(mistake.value).startswith("Line 1: 'run these machine instructions:'. Line 3: 'frobnicate rax'. "
                                         "The processor can't run this: invalid instruction mnemonic 'frobnicate'.")


def test_names_must_be_whole_numbers_with_a_value():
    [problem] = analyse("x is 1.5\nrun these machine instructions:\n    nop {x}\n").problems
    assert "'x' is a decimal number, but machine instructions can only use whole numbers." in str(problem)
    [problem] = analyse("run these machine instructions:\n    inc {nope}\n").problems
    assert "'nope' needs a value before the machine instructions on line 2 can use it." in str(problem)


def test_machine_instructions_are_left_out_of_other_builds():
    from alankar.compiler import check_source
    from alankar.translator import translate
    source = "if building for windows:\n    run these machine instructions:\n        nop\nshow 1\n"
    translate(check_source(source), target="arduino")  # left out: no mistake
    with pytest.raises(AlankarError, match="can't be built for arduino"):
        translate(check_source("run these machine instructions:\n    nop\n"), target="arduino")

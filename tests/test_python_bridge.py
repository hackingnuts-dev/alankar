"""The Python bridge: functions from any Python library, used from Alankar with plain-English wrappers."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.errors import AlankarError

MEDIAN = ("use the Python function median from statistics, which takes a list of decimal numbers and gives back a "
          "decimal number\n")


def _run(source, tmp_path, env=None):
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program.exe", path=program).exe
    return subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path,
                          env=None if env is None else {**os.environ, **env})


def _out(result):
    return result.stdout.decode("utf-8").replace("\r\n", "\n")


def test_a_function_from_the_standard_library(tmp_path):
    source = MEDIAN + "scores is a list of 3, 1, 4, 1, 5\nshow median of scores\nshow median of a list of 1, 2\n"
    assert _out(_run(source, tmp_path)).split() == ["3", "1.5"]


def test_every_kind_crosses_the_bridge(tmp_path):
    source = (
        "use the Python function isqrt from math, which takes a whole number and gives back a whole number\n"
        "use the Python function capwords from string, which takes text and gives back text\n"
        "use the Python function isclose from math, which takes two decimal numbers and gives back yes or no\n"
        "use the Python function sorted from builtins, which takes a list of text and gives back a list of text\n"
        "use the Python function fsum from math, which takes a list of decimal numbers and gives back a decimal number\n"
        "use the Python function list from builtins as letters, which takes text and gives back a list of text\n"
        "show isqrt of 1000001\n"
        'show capwords of "hello from python"\n'
        "show isclose of 0.1 plus 0.2 and 0.3\n"
        'show sorted of a list of "pear", "apple", "fig"\n'
        "show fsum of a list of 0.1, 0.2, 0.3\n"
        'each_letter is letters of "héllo"\nshow the length of each_letter\n')
    assert _out(_run(source, tmp_path)).splitlines() == [
        "1000", "Hello From Python", "yes", "apple, fig, pear", "0.6", "5"]


def test_python_values_and_methods(tmp_path):
    source = ("use the Python function Fraction from fractions, which takes two whole numbers and gives back a Python value\n"
              "use the Python function limit_denominator from fractions.Fraction, which takes a Python value and a "
              "whole number and gives back a Python value\n"
              "use the Python method upper, which takes text and gives back text\n"
              "use the Python method count, which takes text and text and gives back a whole number\n"
              "third is Fraction of 2 and 6\n"
              "show third\n"
              'show "a third is " joined with third\n'
              "show limit_denominator of third and 2\n"
              'show upper of "shout"\n'
              'show count of "banana" and "a"\n')
    assert _out(_run(source, tmp_path)).splitlines() == ["1/3", "a third is 1/3", "1/2", "SHOUT", "3"]


def test_a_library_of_your_own_on_the_python_path(tmp_path):
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "prices.py").write_text(
        "def total(prices):\n    return round(sum(prices) * 1.2, 2)\n"
        "def receipt(items):\n    print('(printed by Python)')\n    return [i.upper() for i in items]\n",
        encoding="utf-8")
    source = ("use the Python function total from shop.prices, which takes a list of decimal numbers and gives back "
              "a decimal number\n"
              "use the Python function receipt from shop.prices, which takes a list of text and gives back a list of text\n"
              'show "Before"\nshow total of a list of 10, 2.5\nfor each line in receipt of a list of "tea", "cake":\n'
              "    show line\nshow \"After\"\n")
    result = _run(source, tmp_path, env={"PYTHONPATH": str(tmp_path)})
    # Python's own output comes out where it was made, between the program's
    assert _out(result).splitlines() == ["Before", "15", "(printed by Python)", "TEA", "CAKE", "After"]


def test_a_python_error_is_a_failure_try_can_handle(tmp_path):
    source = ("use the Python function log from math, which takes a decimal number and gives back a decimal number\n"
              "try to show log of 0; if that fails:\n    show \"no logarithm\"\n"
              "show log of 0\n")
    result = _run(source, tmp_path)
    assert _out(result).splitlines() == ["no logarithm"]
    assert result.returncode != 0
    assert ("Line 4: 'show log of 0'. Python's math.log failed: ValueError: expected a positive input"
            in result.stderr.decode()), result.stderr.decode()


def test_the_wrong_kind_given_back_is_explained(tmp_path):
    source = ("use the Python function dumps from json, which takes a list of whole numbers and gives back a whole number\n"
              "show dumps of a list of 1, 2\n")
    said = _run(source, tmp_path).stderr.decode()
    assert "didn't give back what this program said it would (a whole number)" in said
    assert "it gave back [1, 2] (a str), not a whole number" in said


def test_a_library_that_isnt_installed(tmp_path):
    source = ("use the Python function zeros from not_installed_anywhere.linalg, which takes a whole number and gives "
              "back a Python value\nshow zeros of 3\n")
    said = _run(source, tmp_path).stderr.decode()
    assert "I couldn't load Python's 'not_installed_anywhere.linalg' library" in said
    assert "python -m pip install not_installed_anywhere" in said


def test_threads_take_turns_with_python(tmp_path):
    source = ("use the Python function isqrt from math, which takes a whole number and gives back a whole number\n"
              "results is a channel\n"
              "for each n in a list of 4, 9, 16, 25, at the same time:\n"
              "    send isqrt of n to results\n"
              "set total to 0\ndo this 4 times:\n    add the next message from results to total\nshow total\n")
    assert _out(_run(source, tmp_path)).split() == ["14"]


def test_a_python_that_isnt_there_is_explained(tmp_path):
    """ALANKAR_PYTHON_HOME naming a folder with no Python in it (an empty one, one that isn't there, or a relative
    name): the program stops with a plain message saying what is wrong and how to fix it, never a crash. (On
    Windows it once stopped with an access violation and nothing said: the bridge used getenv undeclared.)"""
    program = tmp_path / "program.alk"
    source = MEDIAN + "show \"before\"\nshow median of a list of 1, 2\n"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program.exe", path=program).exe
    empty = tmp_path / "no-python-here"
    empty.mkdir()
    for home in (str(empty), str(tmp_path / "not-a-folder"), "relative-nowhere"):
        result = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path,
                                env={**os.environ, "ALANKAR_PYTHON_HOME": home})
        said = result.stderr.decode("utf-8", "replace")
        assert result.returncode == 1, (hex(result.returncode & 0xFFFFFFFF), said)  # (a failure, not a crash)
        assert _out(result).split() == ["before"]
        assert "Line 3: 'show median of a list of 1, 2'." in said, said
        assert f"ALANKAR_PYTHON_HOME says Python is at {home}, and there is no Python there" in said, said
        assert "remove the setting to use the Python this program was built with" in said, said


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="(about Linux's Python)")
def test_on_linux_python_is_loaded_when_needed_from_its_library(tmp_path):
    """The program is linked with glibc (as Python is), but not with libpython: it loads Python's library when it
    first needs it, so a computer without Python gets a plain message, and ALANKAR_PYTHON_HOME can choose another
    Python, by its folder or by its library."""
    import sysconfig
    from alankar.bridges.python import python_setup
    program = tmp_path / "program.alk"
    source = MEDIAN + "show median of a list of 3, 1, 4\n"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program", path=program).exe
    needed = subprocess.run(["readelf", "-d", str(exe)], capture_output=True, text=True).stdout
    assert "libc.so.6" in needed and "libpython" not in needed
    library = python_setup().library
    assert Path(library).name == sysconfig.get_config_var("INSTSONAME")
    for home in (python_setup().home, library):
        done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60,
                              env={**os.environ, "ALANKAR_PYTHON_HOME": home})
        assert done.stdout.split() == ["3"], done.stderr
    # Python's prefix is the chosen Python's, not an active virtual environment's (found on the PATH), as on Windows
    source = ("use the Python function import_module from importlib, which takes text and gives back a Python value\n"
              "use the Python function getattr from builtins, which takes a Python value and text and gives back text\n"
              'show getattr of (import_module of "sys") and "prefix"\n')
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "prefix", path=program).exe
    venv = Path(sys.prefix)
    done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "VIRTUAL_ENV": str(venv),
                               "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"})
    assert done.stdout.strip() == python_setup().home, done.stderr


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="(about building for Linux from Windows)")
def test_from_windows_a_program_for_linux_with_python_is_explained(tmp_path):
    from alankar.errors import BuildError
    with pytest.raises(BuildError) as refused:
        build(MEDIAN + "show median of a list of 1, 2\n", tmp_path / "program", target="linux")
    assert "Python functions" in str(refused.value) and "can only be built on Linux" in str(refused.value)


def test_python_speed_is_labelled_on_every_bridged_line():
    analysis = analyse(MEDIAN + "use the C function sqrt\nshow median of a list of 1, 2\n")
    notes = [w for w in analysis.warnings if w.note]
    assert len(notes) == 1 and notes[0].line == 1
    assert "runs through the Python bridge, at Python speed" in notes[0].what
    assert not analysis.problems


def test_strict_mode_doesnt_turn_the_label_into_a_mistake():
    analysis = analyse("use strict mode\n" + MEDIAN + "show median of a list of 1, 2\n")
    assert not analysis.problems and any(w.note for w in analysis.warnings)


@pytest.mark.parametrize("line, said", [
    ("use the Python function median from statistics", "I don't know what the Python function 'median' takes"),
    ("use the Python function median from statistics, which takes a list of yes or no and gives back text",
     "isn't a kind of list I know"),
    ("use the Python method upper, which takes nothing and gives back text", "must take at least one"),
    ("use the C function cube from maths.obj, which takes a list of whole numbers and gives back nothing",
     "a C function can't take or give back a list"),
])
def test_descriptions_that_cant_be_read(line, said):
    problems = analyse(line + "\n").problems
    assert problems and said in problems[0].what


def test_kinds_are_checked_before_the_program_runs():
    problems = analyse(MEDIAN + 'show median of "five"\n').problems
    assert problems and "The Python function 'median' takes a list of decimal numbers here" in problems[0].what


def test_exact_decimals_refuse_decimal_lists():
    problems = analyse("use exact decimals\n" + MEDIAN + "show median of a list of 1.5, 2.5\n").problems
    assert problems and "can't be exact" in problems[0].what


def test_a_python_function_can_only_be_used_on_windows(tmp_path):
    from alankar.backend.web import build_for_web
    program = tmp_path / "p.alk"
    program.write_text(MEDIAN + "show median of a list of 1, 2\n", encoding="utf-8")
    with pytest.raises(AlankarError, match="Python"):
        build_for_web(program.read_text(), program, tmp_path / "web")

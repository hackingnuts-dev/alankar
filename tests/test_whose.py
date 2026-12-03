"""'every student whose marks are more than 80 and paid is yes': after 'whose', every comparison names a field
of the record on its own. A field that is also another name in the program is refused, with 'student's paid'
offered instead."""

import subprocess

import pytest

from alankar.compiler import analyse, build

STUDENTS = ('remember a student with name "Asha" and marks 88 and paid yes\n'
            'remember a student with name "Ravi" and marks 92 and paid no\n'
            'remember a student with name "Bea" and marks 70 and paid yes\n')


def _run(source, tmp_path):
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30).stdout.decode().splitlines()


def test_every_comparison_after_whose_names_a_field(tmp_path):
    source = STUDENTS + (
        'show every student whose marks are more than 80 and paid is yes\n'
        'show every student whose paid is yes and marks are at least 70 and not name is "Bea"\n'
        'show every student whose marks are more than 60 and name ends with "a", sorted by name\n'
        'show the length of (every student whose marks are more than 80 or paid is no)\n'
        'set limit to 80\n'
        'show every student whose marks are more than limit and paid is no\n'
        'show every student whose marks are more than 80 and student\'s paid is yes\n')
    asha = "a student with name Asha and marks 88 and paid yes"
    assert _run(source, tmp_path) == [
        asha, asha, asha, "a student with name Bea and marks 70 and paid yes", "2",
        "a student with name Ravi and marks 92 and paid no", asha]


def test_a_name_that_is_no_field_is_still_that_name(tmp_path):
    source = STUDENTS + 'set ready to yes\nshow every student whose marks are more than 90 and ready is yes\n'
    assert _run(source, tmp_path) == ["a student with name Ravi and marks 92 and paid no"]


@pytest.mark.parametrize("condition", ["paid is yes", "not paid is yes"])
def test_a_field_that_is_also_a_name_is_refused(condition):
    source = STUDENTS + f'set paid to yes\nshow every student whose marks are more than 80 and {condition}\n'
    [problem] = analyse(source).problems
    assert "'paid' here could be the student's paid or the name 'paid'" in problem.what
    assert "student's paid" in problem.fix
    assert problem.fixes and problem.fixes[0].replacement == "student's paid"


def test_the_shorthand_works_with_in_too(tmp_path):
    source = ('kids is a list of (a kid with age 4 and keen yes), (a kid with age 9 and keen no), '
              '(a kid with age 7 and keen yes)\n'
              'show the length of (every kid in kids whose age is more than 5 and keen is yes)\n')
    assert _run(source, tmp_path) == ["1"]


def test_a_field_that_is_not_there_is_explained():
    problems = analyse(STUDENTS + 'show every student whose marks are more than 80 and grade is "A"\n').problems
    assert problems and "grade" in problems[0].what

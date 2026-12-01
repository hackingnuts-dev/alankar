"""alankar tidy: lays programs out the standard way without changing what they mean, and warns."""

import pytest

from alankar.tools import cli
from alankar.tools.tidy import tidy, tidy_text

MESSY = ('note: a messy program\nTotal   is 5\nunused is 3\n  \n\n\nif total is more than 3 :\n'
         '  Show  "big"\n  show ( total plus 1 )times 2\nto double a number:\n     give back number times 2\n'
         'to never used:\n     show 1\nshow double total\nnames is a list of \u201cAsha\u201d ,  "Ravi"   \n\n\n')
TIDY = ('note: a messy program\nTotal is 5\nunused is 3\n\nif total is more than 3:\n    show "big"\n'
        '    show (total plus 1) times 2\n\nto double a number:\n    give back number times 2\n\n'
        'to never used:\n    show 1\n\nshow double total\nnames is a list of "Asha", "Ravi"\n')


def test_tidy_lays_out_spacing_groups_quotes_and_blank_lines():
    assert tidy_text(MESSY) == TIDY
    assert tidy_text(TIDY) == TIDY  # tidying twice changes nothing more


def test_notes_above_a_taught_sentence_stay_with_it():
    source = 'show 1\nnote: doubles a number\nto double a number:\n  give back number times 2\nshow double 2\n'
    assert tidy_text(source) == ('show 1\n\nnote: doubles a number\nto double a number:\n'
                                 '    give back number times 2\n\nshow double 2\n')


def test_tidy_warns_about_names_and_sentences_that_are_never_used():
    result = tidy(MESSY)
    assert result.changed and not result.mistakes
    assert result.warnings == [
        "Line 3: 'unused' is given a value but never used. Use it, or leave it out.",
        "Line 12: 'never used' is taught but never used. Use it, or leave it out.",
        "Line 16: 'names' is given a value but never used. Use it, or leave it out."]


def test_tidy_command_changes_the_file_and_check_says_whether_it_is_tidy(tmp_path, capsys):
    program = tmp_path / "messy.alk"
    program.write_text(MESSY, encoding="utf-8")
    assert cli.main(["tidy", "--check", str(program)]) == 1
    assert program.read_text(encoding="utf-8") == MESSY  # --check changes nothing
    assert cli.main(["tidy", str(program)]) == 0
    assert program.read_text(encoding="utf-8") == TIDY
    assert cli.main(["tidy", "--check", str(program)]) == 0
    printed = capsys.readouterr().out
    assert "messy.alk: 14 lines would change." in printed and "Tidied messy.alk" in printed
    assert "messy.alk is tidy." in printed


@pytest.mark.parametrize("name", ["01_01_comments", "05_13_generators", "12_04_channels"])
def test_tidy_never_changes_what_a_program_means(name):
    from pathlib import Path
    source = (Path(__file__).parent / "parity" / f"{name}.alk").read_text(encoding="utf-8")
    tidy(source)  # raises TidyError if the meaning would change

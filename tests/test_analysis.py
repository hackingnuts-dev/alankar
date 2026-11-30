"""analyse(): what editors see. Every mistake at once, with exact spans and fixes."""

from alankar.compiler import analyse
from alankar.kinds import Kind


def test_reports_every_mistake_not_just_the_first():
    source = 'shw "a"\ntotal is 5\nshow totl\nshow "oops\nshow total\n'
    problems = analyse(source).problems
    assert [p.line for p in problems] == [1, 3, 4]


def test_did_you_mean_has_span_and_fix():
    [problem] = analyse("total is 5\nshow totl\n").problems
    assert problem.span == (5, 9)  # just the word 'totl'
    assert problem.fixes[0].replacement == "total"


def test_unknown_sentence_fix_replaces_first_word():
    [problem] = analyse('  \nshw "hi"\n').problems
    assert problem.span == (0, 3)
    assert problem.fixes[0].replacement == "show"


def test_missing_quote_fix_adds_quote():
    [problem] = analyse('show "Hello\n').problems
    assert problem.span == (5, 11)
    assert problem.fixes[0].replacement == '"Hello"'


def test_unquoted_words_fix_wraps_in_quotes():
    [problem] = analyse("show Hello, world\n").problems
    assert problem.fixes[0].replacement == '"Hello, world"'


def test_names_and_their_kinds_are_reported():
    names = analyse('total is 5\nname is "Asha"\nprice is 2.5\n').names
    assert {n: (i.kind, i.line) for n, i in names.items()} == {
        "total": (Kind.WHOLE, 1), "name": (Kind.TEXT, 2), "price": (Kind.DECIMAL, 3),
    }


def test_clean_program_has_no_problems():
    assert analyse('note: hi\nshow "Hello, world"\n').problems == []

"""alankar interactive: one sentence at a time, each shown straight away."""

from alankar.tools.interactive import main


def _session(*typed: str) -> list[str]:
    """Type these lines into a session; what it says back (after the welcome)."""
    lines = iter(typed)
    said: list[str] = []

    def read(prompt: str) -> str:
        try:
            return next(lines)
        except StopIteration:
            raise EOFError from None

    assert main(read=read, say=said.append) == 0
    return said[1:]


def test_values_are_shown_and_sentences_are_kept():
    assert _session("total is 5", "total times 2", "add 1 to total", "total", "exit") == ["10", "6"]


def test_a_group_of_steps_is_typed_until_an_empty_line():
    said = _session("to double a number:", "give back number times 2", "", "show double 21",
                    "repeat 2 times:", '    show "hi"', "")
    assert said == ["42", "hi\nhi", ""]


def test_a_mistake_is_explained_and_not_kept():
    said = _session("total is 5", "show totl", "the program so far")
    assert said == ["I don't know the name 'totl'. Did you mean 'total'?", "total is 5", ""]


def test_answers_are_asked_once_and_remembered():
    asked = []
    lines = iter(["ask for age", "41", "show age plus 1", "show age"])
    said: list[str] = []

    def read(prompt):
        asked.append(prompt)
        try:
            return next(lines)
        except StopIteration:
            raise EOFError from None

    main(read=read, say=said.append)
    assert "age? " in asked and asked.count("age? ") == 1
    assert said[1:] == ["42", "41", ""]


def test_a_sentence_that_stops_the_program_is_not_kept():
    said = _session('n is the number in "x"', "the program so far")
    assert said == ['"x" isn\'t a number.', "(That sentence stopped the program, so it isn't kept.)", "(nothing yet)", ""]

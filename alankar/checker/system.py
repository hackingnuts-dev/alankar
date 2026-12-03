"""Checking the system and device pillar's values and sentences (alankar/bridges/system/pillar.py: OPERATIONS):
each is given values of the kinds its operation takes, and a sentence that changes the computer is only in a program
that starts with 'allow hardware changes'."""

from __future__ import annotations

from ..bridges.system.pillar import OPERATIONS, PROGRAM, PROGRAM_OR_ID
from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
NUMBER = "number"


def check_values(checker, op: str, values: list, line) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if (given == wanted or (wanted == NUMBER and given in NUMBERS)
                or (wanted == PROGRAM_OR_ID and given in (Kind.WHOLE, PROGRAM))):
            continue
        wants = ("a number" if wanted == NUMBER else wanted if wanted == PROGRAM_OR_ID else a(wanted))
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{line.text_at(value.span)}' is "
                           f"{a(given)}.", at=line, fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives


def check_step(checker, sentence) -> None:
    """A sentence that changes the computer: only after 'allow hardware changes'."""
    if not checker.allows_hardware:
        raise AlankarError(f"'{OPERATIONS[sentence.op].words}' changes the computer, so a program does it only when "
                           f"it starts with 'allow hardware changes'.", at=sentence.line,
                           why="Then whoever runs a program can see at its top that it changes the computer.",
                           fix="Write 'allow hardware changes' as the program's first line.")
    check_values(checker, sentence.op, sentence.values, sentence.line)


def check_allow(checker, sentence) -> None:
    if not (checker.program_sentences and checker.program_sentences[0] is sentence):
        raise AlankarError("'allow hardware changes' must be the program's first line.", at=sentence.line,
                           why="Then whoever runs a program can see at its top that it changes the computer.",
                           fix="Move it to the top of the program.")

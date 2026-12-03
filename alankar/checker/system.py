"""Checking the system and device pillar's values and sentences (alankar/bridges/system/pillar.py: OPERATIONS):
each is given values of the kinds its operation takes."""

from __future__ import annotations

from ..bridges.system.pillar import OPERATIONS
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
        if given == wanted or (wanted == NUMBER and given in NUMBERS):
            continue
        wants = "a number" if wanted == NUMBER else a(wanted)
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{line.text_at(value.span)}' is "
                           f"{a(given)}.", at=line, fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives

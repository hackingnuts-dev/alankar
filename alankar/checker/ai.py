"""Checking the AI pillar's sentences and values: each is given values of the kinds its operation takes
(alankar/bridges/torch/pillar.py: OPERATIONS)."""

from __future__ import annotations

from ..bridges.torch.pillar import NUMBERS, OPERATIONS, ROWS
from ..errors import AlankarError
from ..kinds import Kind, ListKind

_NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_SAID = {NUMBERS: "a list of numbers", ROWS: "a list of lists of numbers (one list for each example)"}


def check_values(checker, op: str, values: list, line) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if wanted is NUMBERS:
            fits = isinstance(given, ListKind) and given.item in _NUMBERS
        elif wanted is ROWS:
            fits = isinstance(given, ListKind) and isinstance(given.item, ListKind) and given.item.item in _NUMBERS
        else:
            fits = given == wanted
        if fits and wanted in (NUMBERS, ROWS) and checker.exact and decimal_numbers(given):
            raise AlankarError(f"'{operation.words}' can't take exact decimals.", at=line,
                               why="A network works with ordinary decimals; 'use exact decimals' keeps every "
                                   "decimal in this program exact.",
                               fix="Leave out 'use exact decimals', or give it whole numbers.", span=value.span)
        if fits:
            continue
        written = line.text_at(value.span)
        wants = _SAID.get(wanted) or a(wanted)
        why = {"a network": "Make one with 'create a network called reader with layers of 784, 128 and 10'.",
               "a data set": "Make one with 'the handwritten digits for training', or 'a data set from rows and "
                             "answers'."}.get(wants, "")
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{written}' is {a(given)}.", at=line,
                           why=why, fix="Give it a value of that kind.", span=value.span)


def check_step(checker, step) -> None:
    check_values(checker, step.op, step.values, step.line)
    gives = OPERATIONS[step.op].gives
    if step.name is not None and gives is not None:
        checker.give(step.name, gives, step.line, step.name_span)
        checker.something.add(step.name)
        checker._asked.discard(step.name)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives


def decimal_numbers(kind) -> bool:
    """Are the numbers in this list (or these lists) decimals? (the bridge is told, so it reads them right)"""
    while isinstance(kind, ListKind):
        kind = kind.item
    return kind is Kind.DECIMAL

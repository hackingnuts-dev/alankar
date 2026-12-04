"""Checking the images and vision pillar's values and sentences (alankar/bridges/vision/pillar.py: OPERATIONS): each
is given values of the kinds its operation takes. 'save photo to "small.jpg"' is the AI pillar's words, which
become this pillar's when what is saved is a picture."""

from __future__ import annotations

from ..bridges.vision.pillar import NUMBER, OPERATIONS, PICTURE, SAVED_AS
from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_SAID = {NUMBER: "a number"}
_HOW = {"a picture": "Make one first: 'photo is a picture from \"holiday.jpg\"'."}


def check_values(checker, op: str, values: list, line, span) -> None:
    from .checker import a
    operation = OPERATIONS[op]
    if checker.exact:
        raise AlankarError(f"'{operation.words}' can't be used with exact decimals.", at=line,
                           why="Pictures are worked out with ordinary decimals.",
                           fix="Leave out 'use exact decimals'.", span=span)
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if (given in NUMBERS) if wanted is NUMBER else given == wanted:
            continue
        written = line.text_at(value.span) if value.span else "this"
        wants = _SAID.get(wanted) or a(wanted)
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{written}' is {a(given)}.", at=line,
                           why=_HOW.get(wants, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    return OPERATIONS[expr.op].gives


def saved(checker, step) -> bool:
    """'save photo to "small.jpg"' is read as the AI pillar's 'save'; with a picture it is this pillar's."""
    from ..reader.tree import TextLiteral
    if step.op not in ("save", "picture save") or len(step.values) < 2:
        return False
    try:
        if checker.kind_of(step.values[0]) != PICTURE:
            return False
    except AlankarError:
        return False
    step.op = "picture save"
    check_values(checker, "save", step.values, step.line, None)
    name = step.values[1]
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(SAVED_AS):
        raise AlankarError(f"\"{name.value}\" doesn't end with .png, .jpg, .jpeg or .bmp.", at=step.line,
                           why="The ending says which kind of picture file to save: PNG (exact), JPEG (smaller, for "
                               "photos) or BMP.",
                           fix="End the name with .png or .jpg.", span=name.span)
    return True

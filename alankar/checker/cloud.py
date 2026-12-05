"""Checking the cloud pillar's values and sentences (alankar/bridges/cloud/pillar.py): each is given values of the
kinds its operation takes. 'save f to "copy.txt"' (read as the AI pillar's) is this pillar's when f is a cloud
file."""

from __future__ import annotations

from ..bridges.cloud.pillar import CLOUD_FILE, CLOUD_FILES, OPERATIONS, TEXTS
from ..errors import AlankarError
from ..kinds import Kind

_HOW = {CLOUD_FILE: "Make one first: 'notes is a cloud copy of \"notes.txt\"'."}


def _a(kind) -> str:
    from .checker import a
    return {CLOUD_FILE: "a cloud file", CLOUD_FILES: "a list of cloud files",
            TEXTS: "a list of text"}.get(kind) or a(kind)


def check_values(checker, op: str, values: list, line) -> None:
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given == wanted:
            continue
        written = line.text_at(value.span) if value.span else "this"
        raise AlankarError(f"'{operation.words}' needs {_a(wanted)} here, but '{written}' is {_a(given)}.", at=line,
                           why=_HOW.get(wanted, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    check_values(checker, step.op, step.values, step.line)


def saved(checker, step) -> bool:
    """'save f to "copy.txt"' is read as the AI pillar's 'save'; with a cloud file it is this pillar's: fetched."""
    if step.op not in ("save", "cloud save") or len(step.values) < 2:
        return False
    try:
        kind = checker.kind_of(step.values[0])
    except AlankarError:
        return False
    if kind != CLOUD_FILE:
        return False
    step.op = "cloud save"
    check_values(checker, "download", step.values, step.line)
    return True

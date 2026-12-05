"""Checking the cloud pillar's values and sentences (alankar/bridges/cloud/pillar.py): each is given values of the
kinds its operation takes. 'the result of counter on f' runs on a cloud file or on text; 'save f to "copy.txt"' (read
as the AI pillar's) is this pillar's when f is a cloud file. A cloud function's program is written out, as a .alk
file's name, because it is built into a package with the program."""

from __future__ import annotations

from ..bridges.cloud.pillar import CLOUD_FILE, CLOUD_FILES, CLOUD_FUNCTION, OPERATIONS, TEXTS
from ..errors import AlankarError
from ..kinds import Kind

_HOW = {CLOUD_FILE: "Make one first: 'notes is a cloud copy of \"notes.txt\"'.",
        CLOUD_FUNCTION: "Make one first: 'counter is a cloud function from \"word_count.alk\"'."}


def _a(kind) -> str:
    from .checker import a
    return {CLOUD_FILE: "a cloud file", CLOUD_FUNCTION: "a cloud function", CLOUD_FILES: "a list of cloud files",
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
    from ..reader.tree import TextLiteral
    if expr.op == "run":
        given = checker.kind_of(expr.values[1])
        expr.op = "run on file" if given == CLOUD_FILE else "run on text"
    if expr.op == "function":
        program = expr.values[0]
        if not isinstance(program, TextLiteral) or not program.value.lower().endswith(".alk"):
            raise AlankarError("A cloud function is made from an Alankar program written out here, such as "
                               "\"word_count.alk\".", at=expr.line,
                               why="The program is built for the cloud when this program is built, and goes with it.",
                               fix="Write the program's file name in quotes, ending with .alk.", span=program.span)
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

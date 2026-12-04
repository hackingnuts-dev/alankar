"""Checking the healthcare pillar's values and sentences (alankar/bridges/healthcare/pillar.py: OPERATIONS): each is
given values of the kinds its operation takes. Three sentences are other pillars' words, which become this pillar's
when what they are given is a heart signal: 'the part of ecg from 10 to 20 seconds' (the signals pillar's), 'show
ecg in a window' (the design pillar's) and 'save ecg to "trace.png"' (the AI pillar's)."""

from __future__ import annotations

from ..bridges.healthcare.pillar import HEART, NUMBER, OPERATIONS, SCAN
from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_SAID = {NUMBER: "a number"}
_HOW = {"a heart signal": "Make one first: 'ecg is a heart signal from \"100.hea\"' or 'ecg is a made up heart "
                          "signal of 72 beats a minute for 30 seconds'.",
        "a scan": "Make one first: 'scan is a scan from \"scans/head\"', 'scan is a made up scan of 40 slices' or "
                  "'scan is the sample scan'."}


def _kind(checker, expr):
    try:
        return checker.kind_of(expr)
    except AlankarError:
        return None


def check_values(checker, op: str, values: list, line, span) -> None:
    from .checker import a
    operation = OPERATIONS[op]
    if checker.exact:
        raise AlankarError(f"'{operation.words}' can't be used with exact decimals.", at=line,
                           why="Heart signals are worked out with ordinary decimals.",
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


def part(checker, expr) -> bool:
    """'the part of ecg from 10 to 20 seconds': is it a heart signal's (then it is this pillar's)?"""
    if expr.op not in ("part", "health part") or _kind(checker, expr.values[0]) != HEART:
        return False
    expr.op = "health part"
    check_values(checker, "part", expr.values, expr.line, expr.span)
    expr.kind = HEART
    return True


def viewed(checker, step) -> bool:
    """'show ecg in a window' is read as the design pillar's; with a heart signal or a scan it is this pillar's."""
    if step.op not in ("view", "health view"):
        return False
    kind = _kind(checker, step.values[0])
    if kind not in (HEART, SCAN):
        return False
    step.op = "health view"
    step.health_op = "view heart" if kind == HEART else "view scan"
    check_values(checker, step.health_op, step.values, step.line, None)
    return True


def check_step(checker, step) -> None:
    """'mark 120, 200 on slice 40 of scan as "a bead"', 'save slice 40 of scan to "slice.png"'."""
    from ..reader.tree import TextLiteral
    check_values(checker, step.op, step.values, step.line, None)
    if step.op == "save slice":
        name = step.values[2]
        if isinstance(name, TextLiteral) and not name.value.lower().endswith(".png"):
            raise AlankarError(f"A slice is saved as a PNG picture, but \"{name.value}\" doesn't end with .png.",
                               at=step.line, fix="End the name with .png.", span=name.span)


def saved(checker, step) -> bool:
    """'save ecg to "trace.png"' is read as the AI pillar's 'save'; with a heart signal it is this pillar's."""
    from ..reader.tree import TextLiteral
    if step.op not in ("save", "health save") or len(step.values) < 2 or _kind(checker, step.values[0]) != HEART:
        return False
    step.op = "health save"
    step.health_op = "save heart"
    check_values(checker, "save heart", step.values, step.line, None)
    name = step.values[1]
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(".png"):
        raise AlankarError(f"A heart signal is saved as a picture of its trace, but \"{name.value}\" doesn't end "
                           f"with .png.", at=step.line,
                           why="It is drawn on ECG paper, as a PNG picture (a heart signal's file is read, not "
                               "written).",
                           fix="End the name with .png.", span=name.span)
    return True

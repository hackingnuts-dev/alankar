"""Warnings for steps that can never run.

    to greet a person:
        give back "hi"
        show "never shown"      <- warned: 'give back' on the line above always leaves first

A step can never run when the step before it always leaves its group of
steps: 'give back', 'stop', 'skip', 'fail with', an if whose every way
leaves, a 'depending on' whose every case (with an 'otherwise:') leaves,
or a 'repeat forever:' with no 'stop' inside it. Only the first such step
in each group is reported. These are warnings, not mistakes: the program
is still built.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..reader.tree import (Together, Meanwhile, StopProgram, Depending, FailWith, GiveBack, If, Repeat, Skip, Stop, Teach, While, When, ForEach,
                           ForRange, YesNoLiteral)

_LOOPS = (Repeat, While, ForEach, ForRange)


def unreachable_steps(sentences: list) -> list[AlankarError]:
    """Every step that can never run, as warnings, in line order."""
    found: list[AlankarError] = []
    _check_group(sentences, found)
    found.sort(key=lambda w: w.line or 0)
    return found


def _check_group(sentences: list, found: list[AlankarError]) -> None:
    reason = None
    for sentence in sentences:
        if reason is not None and not isinstance(sentence, Teach):
            why, number = reason
            found.append(AlankarError(
                f"This step can never run, because {why}.",
                at=sentence.line, fix=f"Remove it or move it above line {number}.", warning=True))
            reason = None
            break
        for inner in _groups_in(sentence):
            _check_group(inner, found)
        if reason is None:
            reason = _always_leaves(sentence)


def _groups_in(sentence) -> list[list]:
    if isinstance(sentence, Together):  # each step runs by itself
        return [[step] for step in sentence.body]
    if isinstance(sentence, Meanwhile):
        return [[sentence.started], sentence.body]
    groups = [getattr(sentence, "body", None) or []]
    if isinstance(sentence, If):
        groups.append(sentence.otherwise or [])
    if isinstance(sentence, Depending):
        groups = [case.body for case in sentence.body if isinstance(case, When)]
    return groups


def _leaves(steps: list) -> bool:
    return any(_always_leaves(step) for step in steps)


def _always_leaves(sentence) -> tuple[str, int] | None:
    """(how it is said, its line) if this step never lets the next one run."""
    number = sentence.line.number
    match sentence:
        case GiveBack():
            return f"'give back' on line {number} always leaves first", number
        case Stop():
            return f"'stop' on line {number} always leaves first", number
        case Skip():
            return f"'skip' on line {number} always leaves first", number
        case FailWith():
            return f"'fail with' on line {number} always leaves first", number
        case StopProgram():
            return f"'stop the program' on line {number} always ends it first", number
        case If(body=body, otherwise=otherwise) if otherwise is not None and _leaves(body) and _leaves(otherwise):
            return f"every way through the if on line {number} leaves first", number
        case Depending(body=cases) if cases and isinstance(cases[-1], When) and (
                cases[-1].values is None or getattr(sentence, "complete", False)) and all(
                isinstance(c, When) and _leaves(c.body) for c in cases):  # (complete: yes and no, every choice)
            return f"every case of the 'depending on' on line {number} leaves first", number
        case While(condition=YesNoLiteral(value=True), body=body) if not _stops(body):
            return f"'repeat forever' on line {number} never ends (nothing inside it says 'stop')", number
    return None


def _stops(steps: list) -> bool:
    """Is there a 'stop' for this loop in these steps (not one that belongs to a loop inside)?"""
    for step in steps:
        if isinstance(step, Stop):
            return True
        if isinstance(step, _LOOPS) or isinstance(step, Teach):
            continue
        if any(_stops(group) for group in _groups_in(step)):
            return True
    return False

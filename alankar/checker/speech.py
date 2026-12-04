"""Checking the speech and language pillar's values and sentences (alankar/bridges/speech/pillar.py: OPERATIONS):
each is given values of the kinds its operation takes; a translation on this computer is into English or Hindi (any
other language is the AI's: 'translated into French by the AI'); and 'play clip' (read as the games pillar's 'play')
is this pillar's when clip is a sound."""

from __future__ import annotations

from ..bridges.speech.pillar import LANGUAGES, OPERATIONS
from ..bridges.signals.pillar import SOUND
from ..errors import AlankarError

_HOW = {"a sound": "Make one first: 'clip is a recording of 5 seconds from the microphone' or 'clip is a sound from "
                   "\"note.wav\"'.",
        "a list of text": "Write the commands as a list: 'commands is a list of \"lights on\", \"lights off\"'."}


def check_values(checker, op: str, values: list, line, span) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given == wanted:
            continue
        written = line.text_at(value.span) if value.span else "this"
        wants = "a sound" if wanted == SOUND else a(wanted)
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{written}' is {a(given)}.", at=line,
                           why=_HOW.get(wants, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    if expr.op == "translate" and expr.values[1].value not in LANGUAGES:
        language = expr.values[1].value
        raise AlankarError(f"Text is translated on this computer into English or Hindi, not {language}.",
                           at=expr.line,
                           why="The translators that come with Alankar know English and Hindi; the AI knows many "
                               "more languages, but it is asked over the internet.",
                           fix=f"Write 'translated into {language} by the AI' (it needs OPENROUTER_API_KEY), or "
                               f"translate into English or Hindi.", span=expr.values[1].span)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    check_values(checker, step.op, step.values, step.line, None)


def played(checker, step) -> bool:
    """'play clip' is read as the games pillar's 'play' (a video); with a sound it is this pillar's. Is it?"""
    if step.op != "play video" or len(step.values) != 1:
        return False
    try:
        if checker.kind_of(step.values[0]) != SOUND:
            return False
    except AlankarError:
        return False
    step.op = "play sound"
    return True

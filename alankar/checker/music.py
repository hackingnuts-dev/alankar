"""Checking the sound and music pillar's values (alankar/bridges/music/pillar.py): each is given values of the kinds
its operation takes; a note's, chord's or tune's name written out is checked here, so a wrong one is found before
the program runs."""

from __future__ import annotations

from ..bridges.music.pillar import OPERATIONS
from ..bridges.signals.pillar import NUMBER, SOUND
from ..errors import AlankarError
from ..kinds import Kind
from .signals import NUMBERS, not_exact

_NOTE_LETTERS = set("ABCDEFGabcdefg")


def _a(kind) -> str:
    from .checker import a
    return "a sound" if kind == SOUND else "a number" if kind is NUMBER else a(kind)


def check_values(checker, op: str, values: list, line, span) -> None:
    operation = OPERATIONS[op]
    not_exact(checker, line, span, operation.words)
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given in NUMBERS if wanted is NUMBER else given == wanted:
            continue
        written = line.text_at(value.span) if value.span else "this"
        why = ("Make one first: 'clip is a recording of 3 seconds from the microphone', 'clip is a sound from "
               "\"song.wav\"' or 'clip is a note \"A4\" for 1 beat'." if wanted == SOUND else "")
        raise AlankarError(f"'{operation.words}' needs {_a(wanted)} here, but '{written}' is {_a(given)}.", at=line,
                           why=why, fix="Give it a value of that kind.", span=value.span)


def _note_written(text: str) -> bool:
    """Is this a note's name, as the bridge reads one ("A4", "C#5", "Bb3", "c")?"""
    s = text.strip()
    if not s or s[0] not in _NOTE_LETTERS:
        return False
    rest = s[1:]
    while rest[:1] in ("#", "b", "♯", "♭") and rest:
        rest = rest[1:]
    return rest == "" or rest.lstrip("-").isdigit() and -1 <= int(rest) <= 9


def kind_of_value(checker, expr):
    from ..reader.tree import TextLiteral
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    first = expr.values[0] if expr.values else None
    if isinstance(first, TextLiteral) and expr.op in ("note", "frequency of") and not _note_written(first.value):
        raise AlankarError(f"\"{first.value}\" isn't a note.", at=expr.line,
                           why="A note is a letter from A to G, then # (sharp) or b (flat) if it has one, then its "
                               "octave: \"A4\" is 440 hertz, \"C4\" is middle C.",
                           fix="Write it like \"A4\", \"C#5\" or \"Bb3\".", span=first.span)
    return OPERATIONS[expr.op].gives

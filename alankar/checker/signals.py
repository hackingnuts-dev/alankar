"""Checking the signals pillar's values and sentences (alankar/bridges/signals/pillar.py: OPERATIONS): each is given
values of the kinds its operation takes; 'plus', 'times' and 'joined with' with a sound mix, scale and join sounds;
and 'save clip to "clip.wav"' (read as the AI pillar's 'save') saves a sound."""

from __future__ import annotations

from ..bridges.signals.pillar import NUMBER, OPERATIONS, SOUND
from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_SAID = {NUMBER: "a number", "a sound": "a sound"}
_HOW = {"a sound": "Make one first: 'clip is a recording of 3 seconds from the microphone', 'clip is a sound from "
                   "\"call.wav\"' or 'clip is a tone of 440 hertz for 1 second'."}


def not_exact(checker, line, span, words: str) -> None:
    if checker.exact:
        raise AlankarError(f"'{words}' can't be used with exact decimals.", at=line,
                           why="Sounds are worked out with ordinary decimals; 'use exact decimals' keeps every "
                               "decimal in this program exact.",
                           fix="Leave out 'use exact decimals'.", span=span)


def is_sound(checker, expr) -> bool:
    """Is this value a sound (so plus, times and joined with mix, scale and join it)?"""
    try:
        return checker.kind_of(expr) == SOUND
    except AlankarError:
        return False


def check_values(checker, op: str, values: list, line, span) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    not_exact(checker, line, span, operation.words)
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        fits = given in NUMBERS if wanted is NUMBER else given == wanted
        if fits:
            continue
        written = line.text_at(value.span) if value.span else "this"
        wants = _SAID.get(wanted) or a(wanted)
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{written}' is {a(given)}.", at=line,
                           why=_HOW.get(wants, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    check_values(checker, step.op, step.values, step.line, None)


def save_to(checker, step) -> bool:
    """'save clip to "clip.wav"' is read as the AI pillar's 'save reader to digits.net'; with a sound it is this
    pillar's. Is it?"""
    from ..reader.tree import TextLiteral
    if step.op != "save" or not is_sound(checker, step.values[0]):
        return False
    step.op = "sound save"
    check_values(checker, "save", step.values, step.line, None)
    name = step.values[1]
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(".wav"):
        raise AlankarError(f"A sound is saved as a WAV file, but \"{name.value}\" doesn't end with .wav.",
                           at=step.line, why="Sounds are written as WAV files, which every sound program opens.",
                           fix="End the name with .wav.", span=name.span)
    return True


_OPS = {"plus": "mix", "times": "scale", "join": "join"}


def arithmetic(checker, expr) -> None:
    """a plus b (heard together), a joined with b (one after the other), a times 0.5 (quieter)."""
    from .checker import a
    op = _OPS.get(expr.op)
    left, right = checker.kind_of(expr.left), checker.kind_of(expr.right)
    if op == "scale" and left in NUMBERS and right == SOUND:  # (0.5 times clip)
        expr.left, expr.right = expr.right, expr.left
        left, right = right, left
    if op is None or left != SOUND or right != (Kind.DECIMAL if op == "scale" else SOUND) and not (
            op == "scale" and right in NUMBERS):
        said = {"mix": "two sounds", "join": "two sounds", "scale": "a sound and a number"}.get(op)
        raise AlankarError(f"With sounds, '{expr.word or expr.op}' "
                           + (f"needs {said}, but this has {a(left)} and {a(right)}." if said else "can't be used."),
                           at=expr.line,
                           why="'a plus b' plays two sounds at once, 'a joined with b' one after the other, and 'a "
                               "times 0.5' makes a sound quieter (2 is twice as loud).",
                           fix="Use one of those, with a sound on the left.", span=expr.span)
    not_exact(checker, expr.line, expr.span, expr.word or expr.op)
    expr.sound_op = op
    expr.kind = SOUND

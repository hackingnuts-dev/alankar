"""Translating the signals pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/signals), with numbers given as decimals."""

from __future__ import annotations

from ..bridges.signals.pillar import NUMBER, OPERATIONS
from ..kinds import Kind
from . import instructions as ins


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # no microphone, a file that isn't a WAV file, a length that is 0, ...
    return target


def given(translator, op: str, values: list) -> list:
    made = []
    for value, wanted in zip(values, OPERATIONS[op].takes):
        operand = translator.value(value)
        made.append(translator.as_kind(operand, Kind.DECIMAL) if wanted is NUMBER else operand)
    return made


def value(translator, expr):
    """The Operand for one of the pillar's values."""
    return call(translator, expr.op, given(translator, expr.op, expr.values))


def step(translator, sentence) -> None:
    call(translator, sentence.op, given(translator, sentence.op, sentence.values))


def save(translator, values) -> None:
    call(translator, "save", given(translator, "save", values))  # save clip to "clip.wav"


def arithmetic(translator, expr):
    """a plus b, a joined with b, a times 0.5."""
    op = expr.sound_op
    return call(translator, op, given(translator, op, [expr.left, expr.right]))

"""Translating the healthcare pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/healthcare), with numbers given as decimals; and a program that uses it shows "Educational tool,
not a medical device" before anything else."""

from __future__ import annotations

from ..bridges.healthcare.pillar import NOTICE, NUMBER, OPERATIONS
from ..kinds import Kind
from . import instructions as ins
from .instructions import Constant


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a file that isn't there, a format it can't read, a window that can't open, ...
    return target


def given(translator, op: str, values: list) -> list:
    made = []
    for value, wanted in zip(values, OPERATIONS[op].takes):
        operand = translator.value(value)
        made.append(translator.as_kind(operand, Kind.DECIMAL) if wanted is NUMBER else operand)
    return made


def value(translator, expr):
    op = "part" if expr.op == "health part" else expr.op
    return call(translator, op, given(translator, op, expr.values))


def step(translator, sentence) -> None:
    """show ecg in a window, save ecg to "trace.png"."""
    op = sentence.health_op
    call(translator, op, given(translator, op, sentence.values))


def scan_step(translator, sentence) -> None:
    """mark 120, 200 on slice 40 of scan as "a bead", save slice 40 of scan to "slice.png"."""
    call(translator, sentence.op, given(translator, sentence.op, sentence.values))


def notice(translator) -> None:
    """The first thing a healthcare program shows."""
    translator.out.append(ins.ShowValue(Constant(Kind.TEXT, NOTICE + ".")))

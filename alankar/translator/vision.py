"""Translating the images and vision pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/vision), with numbers given as decimals where the operation takes any number."""

from __future__ import annotations

from ..bridges.vision.pillar import NUMBER, OPERATIONS
from ..kinds import Kind
from . import instructions as ins


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a file that isn't there, a picture it can't read, a model that isn't there, ...
    return target


def given(translator, op: str, values: list) -> list:
    made = []
    for value, wanted in zip(values, OPERATIONS[op].takes):
        operand = translator.value(value)
        made.append(translator.as_kind(operand, Kind.DECIMAL) if wanted is NUMBER else operand)
    return made


def value(translator, expr):
    return call(translator, expr.op, given(translator, expr.op, expr.values))

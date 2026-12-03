"""Translating the system and device pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/system)."""

from __future__ import annotations

from ..bridges.system.pillar import OPERATIONS
from ..checker.system import NUMBER
from ..kinds import Kind
from . import instructions as ins


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a reading Windows won't give, a change it refuses, ...
    return target


def given(translator, op: str, values: list) -> list:
    made = []
    for value, wanted in zip(values, OPERATIONS[op].takes):
        operand = translator.value(value)
        made.append(translator.as_kind(operand, Kind.DECIMAL) if wanted == NUMBER else operand)
    return made


def value(translator, expr):
    return call(translator, expr.op, given(translator, expr.op, expr.values))


def step(translator, sentence) -> None:
    call(translator, sentence.op, given(translator, sentence.op, sentence.values))

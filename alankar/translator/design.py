"""Translating the design and 3D pillar: each of its values is one call into its bridge (alankar/bridges/design),
with lengths given as decimals (millimetres)."""

from __future__ import annotations

from ..bridges.design.pillar import COMBINE, NUMBER, OPERATIONS
from ..kinds import Kind
from . import instructions as ins


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a size that is 0, a hole that misses, a file that can't be written, ...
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


def combine(translator, expr):
    """plate plus post (joined), plate minus peg (cut)."""
    from .instructions import Constant
    sides = [translator.value(expr.left), translator.value(expr.right)]
    return call(translator, "combine", sides + [Constant(Kind.WHOLE, COMBINE[expr.op])])

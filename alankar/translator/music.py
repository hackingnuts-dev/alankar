"""Translating the sound and music pillar: each of its values is one call into its bridge (alankar/bridges/music),
with numbers given as decimals."""

from __future__ import annotations

from ..bridges.music.pillar import OPERATIONS
from ..bridges.signals.pillar import NUMBER
from ..kinds import Kind
from . import instructions as ins


def value(translator, expr):
    operation = OPERATIONS[expr.op]
    given = []
    for v, wanted in zip(expr.values, operation.takes):
        operand = translator.value(v)
        given.append(translator.as_kind(operand, Kind.DECIMAL) if wanted is NUMBER else operand)
    target = translator.temporary(operation.gives)
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a note that isn't one, a tune written wrongly, a length past an hour, ...
    return target

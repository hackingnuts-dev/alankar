"""Translating the maps and location pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/maps), with numbers given as decimals."""

from __future__ import annotations

from ..bridges.maps.pillar import NUMBER, OPERATIONS
from ..kinds import Kind
from . import instructions as ins


def call(translator, op: str, values: list):
    operation = OPERATIONS[op]
    given = []
    for v, wanted in zip(values, operation.takes):
        operand = translator.value(v)
        given.append(translator.as_kind(operand, Kind.DECIMAL) if wanted is NUMBER else operand)
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a place not in the map data, no road between, a file that isn't GPX, ...
    return target


def value(translator, expr):
    return call(translator, expr.op, expr.values)


def step(translator, sentence) -> None:
    call(translator, sentence.map_op, sentence.values)  # save trip to "trip.gpx", show trip in a window

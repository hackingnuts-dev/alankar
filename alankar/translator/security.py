"""Translating the security and encryption pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/security)."""

from __future__ import annotations

from ..bridges.security.pillar import KEY, KEY_PAIR, OPERATIONS, PRIVATE_KEY
from ..reader.tree import FieldRef
from . import instructions as ins


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a wrong password, a changed file, a file that can't be read, ...
    return target


def given(translator, op: str, values: list) -> list:
    made = []
    for value, wanted in zip(values, OPERATIONS[op].takes):
        if wanted == KEY and value.kind == KEY_PAIR:  # a key pair: its private key
            value = FieldRef(value.line, value, "private key", value.span, span=value.span)
            value.kind = PRIVATE_KEY
        made.append(translator.value(value))
    return made


def value(translator, expr):
    return call(translator, expr.op, given(translator, expr.op, expr.values))


def step(translator, sentence) -> None:
    call(translator, sentence.op, given(translator, sentence.op, sentence.values))

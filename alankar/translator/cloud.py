"""Translating the cloud pillar (alankar/bridges/cloud): each value and sentence is a call into its bridge.

Making something in the cloud, or deleting it, asks first: the bridge gives the question ("" when nothing new would
be made), the program asks it with its own 'ask', and the bridge is given the answer (only yes does anything)."""

from __future__ import annotations

from ..bridges.cloud.pillar import OPERATIONS
from . import instructions as ins


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # not signed in, refused by AWS, no network, a file that isn't there, ...
    return target


def _asking(translator, op: str, given: list):
    from .automation import _asked
    question = call(translator, f"{op} question", given)
    return call(translator, op, [*given, _asked(translator, question)])


def value(translator, expr):
    given = [translator.value(v) for v in expr.values]
    if expr.op in ("upload", "function"):
        return _asking(translator, expr.op, given)  # a cloud copy of "notes.txt", a cloud function from "x.alk"
    return call(translator, expr.op, given)


def step(translator, sentence) -> None:
    if sentence.op == "cleanup":  # clean up the cloud: what was deleted (or why nothing was), shown
        translator.out.append(ins.ShowValue(_asking(translator, "cleanup", [])))
    else:  # save f to "copy.txt"
        call(translator, "download", [translator.value(v) for v in sentence.values])

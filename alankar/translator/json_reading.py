"""Translating JSON reading: each operation is one call into its bridge (alankar/bridges/json_reading/json.c),
which can fail with a message saying what is wrong (a mistake in the JSON, a field that isn't there, a value that
isn't the kind asked for)."""

from __future__ import annotations

from ..bridges.json_reading.pillar import JSON, OPERATIONS
from ..kinds import Kind, ListKind
from ..reader.tree import FieldRef, FieldsOf, Item, KindOf, Length
from . import instructions as ins


def _call(translator, op: str, kind, *given):
    target = translator.temporary(kind)
    translator.out.append(ins.CallBridge(target, OPERATIONS[op], tuple(given)))
    translator.after_risky()
    return target


def items_of(translator, json):
    """A JSON list's items, as a list of JSON values (for 'for each')."""
    return _call(translator, "items", ListKind(JSON), json), ListKind(JSON)


def value(translator, expr):
    match expr:
        case FieldRef(record=record, field=field):
            return _call(translator, "field", JSON, translator.value(record), ins.Constant(Kind.TEXT, field))
        case Item(position=position, items=items):
            return _call(translator, "item", JSON, translator.value(items),
                         translator.as_kind(translator.value(position), Kind.WHOLE))
        case Length(operand=operand):
            return _call(translator, "length", Kind.WHOLE, translator.value(operand))
        case FieldsOf(operand=operand):
            return _call(translator, "fields", ListKind(Kind.TEXT), translator.value(operand))
        case KindOf(operand=operand):
            return _call(translator, "kind", Kind.TEXT, translator.value(operand))
    json = translator.value(expr.values[0])
    if expr.op == "read":
        return _call(translator, "read", JSON, json)
    if expr.op == "as":
        return _call(translator, "as", expr.kind, json, ins.Constant(Kind.TEXT, expr.how))
    null = _call(translator, "is null", Kind.YES_NO, json)
    if expr.op == "is null":
        return null
    negated = translator.temporary(Kind.YES_NO)
    translator.out.append(ins.Not(negated, null))
    return negated

"""Checking JSON reading (alankar/bridges/json_reading/pillar.py): 'the JSON in' reads text; 'as ...', 'is null'
and 'is not null' are given a JSON value. (Reading inside one, with 's, 'item ... of', 'for each', 'the length of'
and 'the fields of', is checked with those sentences, in checker.py.)"""

from __future__ import annotations

from ..bridges.json_reading.pillar import JSON, kind_of_how
from ..errors import AlankarError
from ..kinds import Kind


def _written(expr, value) -> str:
    return expr.line.text_at(value.span) if value.span else "this"


def kind_of_value(checker, expr):
    from .checker import a
    value = expr.values[0]
    given = checker.kind_of(value)
    if expr.op == "read":
        if given is not Kind.TEXT:
            fix = ("It is a JSON value already: read inside it ('data's name'), or turn it into a value ('as text')."
                   if given == JSON else "To write a value as JSON text, use 'as JSON'; 'the JSON in' reads it back.")
            raise AlankarError(f"'the JSON in' reads text, but '{_written(expr, value)}' is {a(given)}.",
                               at=expr.line, why="JSON is text, such as a web page's answer or a file's.", fix=fix,
                               span=value.span)
        return JSON
    words = expr.line.text_at(expr.span)[len(expr.line.text_at(value.span)):].strip() if value.span else expr.op
    if given != JSON:
        if expr.op == "as":
            raise AlankarError(
                f"'{words}' turns a JSON value into Alankar's own, but '{_written(expr, value)}' is {a(given)}.",
                at=expr.line, why="It is for values read with 'the JSON in ...'.",
                fix=("To read JSON text, write 'the JSON in " + _written(expr, value) + " " + words + "'."
                     if given is Kind.TEXT else "Use a JSON value here."), span=value.span)
        raise AlankarError(f"Only a JSON value can be null, and '{_written(expr, value)}' is {a(given)}.",
                           at=expr.line, why="null is JSON's word for nothing.",
                           fix="For Alankar's own values, use 'is nothing'.", span=value.span)
    if expr.op == "as":
        made = kind_of_how(expr.how)
        if "d" in expr.how and checker.exact:  # (JSON's numbers are ordinary decimals, not exact ones)
            raise AlankarError(f"'{words}' can't be used with exact decimals.", at=expr.line,
                               why="A number in JSON is an ordinary decimal; 'use exact decimals' keeps every "
                                   "decimal in this program exact.",
                               fix="Use 'as a whole number' for whole numbers, or 'as text' and 'the number in'.",
                               span=expr.span)
        return made
    return Kind.YES_NO

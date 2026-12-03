"""Translating the science and mathematics pillar: each of its values, and arithmetic with an expression, is one call
into its bridge (alankar/bridges/science), with numbers made into expressions where an expression is wanted."""

from __future__ import annotations

from ..bridges.science.pillar import (ALGEBRA, ARITHMETIC, EXPRESSION, FUNCTIONS, NUMBER, OPERATIONS, SYMBOL)
from ..kinds import Kind
from ..reader.tree import BinaryOp, Compare, MathsFunction, Negate, ScienceValue
from . import instructions as ins
from .instructions import Constant


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives)
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # dividing by zero, an equation it can't solve, a time it can't read, ...
    return target


def algebra(translator, expr):
    """The value as an expression (a number made into one)."""
    operand = translator.value(expr)
    if operand.kind == EXPRESSION:
        return operand
    if operand.kind is Kind.WHOLE:
        return call(translator, "whole", [operand])
    return call(translator, "decimal", [translator.as_kind(operand, Kind.DECIMAL)])


def given(translator, op: str, values: list) -> list:
    made = []
    for value, wanted in zip(values, OPERATIONS[op].takes):
        if value is None:  # (a symbol left out: the expression's one symbol)
            made.append(Constant(Kind.WHOLE, 0))
        elif wanted is ALGEBRA or wanted is SYMBOL:
            made.append(algebra(translator, value))
        elif wanted is NUMBER:
            made.append(translator.as_kind(translator.value(value), Kind.DECIMAL))
        else:
            made.append(translator.value(value))
    return made


def value(translator, expr):
    """The Operand for one of the pillar's values, or for algebra; None if this isn't one."""
    match expr:
        case ScienceValue(op="solutions", values=[Compare(left=left, right=right), symbol]):
            return call(translator, "solutions", given(translator, "solutions", [left, right, symbol]))
        case ScienceValue(op="solutions", values=[equation, symbol]):
            zero = Constant(Kind.WHOLE, 0)
            sides = [algebra(translator, equation), call(translator, "whole", [zero])]
            return call(translator, "solutions", sides + given(translator, "solutions", [None, None, symbol])[2:])
        case ScienceValue(op=op, values=values):
            return call(translator, op, given(translator, op, values))
        case BinaryOp(op=op, left=left, right=right) if expr.kind == EXPRESSION:
            sides = [algebra(translator, left), algebra(translator, right)]
            return call(translator, "arithmetic", sides + [Constant(Kind.WHOLE, ARITHMETIC[op])])
        case Negate(operand=operand) if expr.kind == EXPRESSION:
            return call(translator, "negate", [algebra(translator, operand)])
        case MathsFunction(name=name, operand=operand) if expr.kind == EXPRESSION:
            return call(translator, "function", [algebra(translator, operand), Constant(Kind.WHOLE, FUNCTIONS[name])])
        case Compare(op=op, left=left, right=right) if EXPRESSION in (left.kind, right.kind):
            same = call(translator, "same", [algebra(translator, left), algebra(translator, right)])
            if op == "is":
                return same
            target = translator.temporary(Kind.YES_NO)
            translator.out.append(ins.Not(target, same))
            return target
    return None


def use_symbols(translator, sentence) -> None:
    """'use the symbols x and y': each name holds the symbol of its own name."""
    for name, _ in sentence.names:
        translator.store(name, call(translator, "symbol", [Constant(Kind.TEXT, name)]))

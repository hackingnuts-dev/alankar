"""Translator: checked sentence tree in, internal instructions out."""

from __future__ import annotations

from ..reader.tree import Expr, NameRef, NumberLiteral, Program, Set, Show, TextLiteral
from .instructions import Constant, Instruction, InstructionList, NamedValue, Operand, ShowValue, StoreName


def translate(program: Program) -> InstructionList:
    out: list[Instruction] = []
    for sentence in program.sentences:
        match sentence:
            case Show(value=value):
                out.append(ShowValue(_operand(value)))
            case Set(name=name, value=value):
                out.append(StoreName(name, _operand(value)))
            case _:
                raise TypeError(f"Translator has no rule for {type(sentence).__name__}")
    return InstructionList(out)


def _operand(expr: Expr) -> Operand:
    if expr.kind is None:
        raise ValueError("Translator was given a value the Checker has not checked")
    match expr:
        case TextLiteral(value=v) | NumberLiteral(value=v):
            return Constant(expr.kind, v)
        case NameRef(name=name):
            return NamedValue(name, expr.kind)
        case _:
            raise TypeError(f"Translator has no rule for {type(expr).__name__}")

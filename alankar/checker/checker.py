"""Checker: works out the kind of every value and catches mistakes before building.

This is the only stage that knows about kinds (and, later, units and strict
mode), so every type rule lives here. It fills in `kind` on each value in
the tree and returns the same tree, now checked.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from ..errors import AlankarError, Fix
from ..kinds import WHOLE_MAX, WHOLE_MIN, Kind
from ..reader.tree import Expr, NameRef, NumberLiteral, Program, Sentence, Set, Show, TextLiteral


@dataclass(frozen=True)
class NameInfo:
    name: str
    kind: Kind
    line: int  # where it was first given a value


def check(program: Program) -> Program:
    Checker().check_program(program)
    return program


class Checker:
    def __init__(self) -> None:
        self.names: dict[str, NameInfo] = {}  # every name given a value so far

    def check_program(self, program: Program, problems: list[AlankarError] | None = None) -> None:
        """Without `problems`, stop at the first mistake; with it, collect them all."""
        for sentence in program.sentences:
            try:
                self.check_sentence(sentence)
            except AlankarError as mistake:
                if problems is None:
                    raise
                problems.append(mistake)

    def check_sentence(self, sentence: Sentence) -> None:
        match sentence:
            case Show(value=value):
                self.kind_of(value)
            case Set(name=name, value=value, line=line):
                kind = self.kind_of(value)
                known = self.names.get(name)
                if known is None:
                    self.names[name] = NameInfo(name, kind, line.number)
                elif known.kind is not kind:
                    raise AlankarError(
                        f"I can't give '{name}' a {kind} value.",
                        at=line,
                        why=f"'{name}' was given a {known.kind} on line {known.line}, "
                            f"and a name keeps one kind of value for its whole life.",
                        fix=f"Use a new name for the {kind}.",
                        span=value.span,
                    )
            case _:
                raise TypeError(f"Checker has no rule for {type(sentence).__name__}")

    def kind_of(self, expr: Expr) -> Kind:
        match expr:
            case TextLiteral():
                expr.kind = Kind.TEXT
            case NumberLiteral(value=float()):
                expr.kind = Kind.DECIMAL
            case NumberLiteral(value=int() as number):
                if not WHOLE_MIN <= number <= WHOLE_MAX:
                    raise AlankarError(
                        f"The number {number} is too big.",
                        at=expr.line,
                        why=f"Whole numbers can go up to {WHOLE_MAX}.",
                        fix="Use a smaller number.",
                        span=expr.span,
                    )
                expr.kind = Kind.WHOLE
            case NameRef(name=name):
                if name not in self.names:
                    raise self._unknown_name(expr)
                expr.kind = self.names[name].kind
            case _:
                raise TypeError(f"Checker has no rule for {type(expr).__name__}")
        return expr.kind

    def _unknown_name(self, ref: NameRef) -> AlankarError:
        quoted = f'"{ref.name}"'
        quote_fix = Fix(f"Put {quoted} in double quotes", quoted)
        close = difflib.get_close_matches(ref.name, self.names, n=1, cutoff=0.6)
        if close:
            fix = f"Did you mean '{close[0]}'?"
            fixes = [Fix(f"Change to '{close[0]}'", close[0]), quote_fix]
        else:
            fix = (f"Give it a value first, for example '{ref.name} is 5', or write 'ask for {ref.name}'. "
                   f"If you meant the word itself, put it in double quotes: {quoted}.")
            fixes = [quote_fix]
        return AlankarError(f"I don't know the name '{ref.name}'.", at=ref.line, fix=fix,
                            span=ref.span, fixes=fixes)

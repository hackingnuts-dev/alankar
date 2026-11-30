"""The sentence tree: the agreed shape handed from the Reader to the Checker.

The Reader fills these in. The Checker reads them and fills in each value's
`kind`. Nothing else crosses the boundary between the two stages.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..kinds import Kind
from .lexer import SourceLine


# --- Values (expressions) ---------------------------------------------------

@dataclass
class Expr:
    line: SourceLine
    kind: Kind | None = field(default=None, kw_only=True)            # filled in by the Checker
    span: tuple[int, int] | None = field(default=None, kw_only=True)  # columns in the line


@dataclass
class TextLiteral(Expr):
    value: str


@dataclass
class NumberLiteral(Expr):
    value: int | float


@dataclass
class NameRef(Expr):
    name: str


# --- Sentences --------------------------------------------------------------

@dataclass
class Show:
    line: SourceLine
    value: Expr


@dataclass
class Set:
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    value: Expr


Sentence = Show | Set


@dataclass
class Program:
    sentences: list[Sentence]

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


@dataclass
class BinaryOp(Expr):
    """Two values joined by an operator: plus, minus, times, divide, remainder or join."""
    op: str
    left: Expr
    right: Expr
    word: str = ""  # the operator as written, e.g. "divided by", for messages


@dataclass
class Negate(Expr):
    """'minus 5': the value with its sign turned around."""
    operand: Expr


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
    kind: Kind | None = field(default=None, kw_only=True)  # the name's kind, filled in by the Checker


@dataclass
class Ask:
    """Ask the person using the program for one or more answers."""
    line: SourceLine
    names: list[tuple[str, tuple[int, int]]]  # each name and where it is written
    question: Expr | None = None              # None: the name itself is the question
    kinds: list[Kind] = field(default_factory=list, kw_only=True)  # each answer's kind, from the Checker


Sentence = Show | Set | Ask


@dataclass
class Program:
    sentences: list[Sentence]

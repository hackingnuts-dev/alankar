"""Reader: values, including maths.

A value is quoted text, a number, a name, or maths built from them:

    price times 2
    (a plus b) divided by 2
    the sum of a and b
    the remainder of number divided by 2
    "Hello, " joined with name

Normal maths order: times and divided by are worked out before plus and
minus; joined with comes last; round brackets go first.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import AlankarError, Fix
from .lexer import SourceLine, Token, TokenKind
from .tree import BinaryOp, Expr, Negate, NameRef, NumberLiteral, TextLiteral


@dataclass(frozen=True)
class OperatorHelp:
    written: str   # how it is written, e.g. "a divided by b"
    meaning: str
    example: str


# What values can say: used by the editor (hover, colouring) and to teach the AI.
OPERATORS = (
    OperatorHelp("a plus b", "Adds two numbers.", "show 2 plus 3"),
    OperatorHelp("a minus b", "Takes the second number away from the first. 'minus 5' on its own is negative five.",
                 "show 10 minus 4"),
    OperatorHelp("a times b", "Multiplies two numbers.", "show price times 2"),
    OperatorHelp("a divided by b", "Divides the first number by the second. The answer is a decimal number "
                 "(7 divided by 2 is 3.5). Dividing by zero stops the program with a message.", "show 7 divided by 2"),
    OperatorHelp("the sum of a and b", "Adds two values.", "show the sum of a and b"),
    OperatorHelp("the remainder of a divided by b", "What is left over after dividing a by b.",
                 "show the remainder of 7 divided by 2"),
    OperatorHelp("a joined with b", "Puts two values together as text. Numbers are turned into text first.",
                 'show "Hello, " joined with name'),
    OperatorHelp("( ... )", "Round brackets group maths, so it is worked out first.", "show (2 plus 3) times 4"),
)
OPERATOR_WORDS = {"plus", "minus", "times", "divided", "joined", "sum", "remainder"}
# Words that join an operator, for colouring.
OPERATOR_JOINING_WORDS = OPERATOR_WORDS | {"with", "by", "of"}


def operator_help(word: str) -> OperatorHelp | None:
    """The help for an operator word, e.g. 'divided' -> 'a divided by b'."""
    word = {"with": "joined", "by": "divided"}.get(word, word)
    return next((o for o in OPERATORS if word in o.written.split()), None)


class _Stuck(Exception):
    def __init__(self, at: int, missing: str = ""):
        self.at = at            # index of the token that could not be read (len(tokens) = ran out)
        self.missing = missing  # what was expected there, if known


class _Parser:
    def __init__(self, tokens: list[Token], line: SourceLine):
        self.tokens, self.line, self.i = tokens, line, 0

    def word(self, ahead: int = 0) -> str | None:
        j = self.i + ahead
        if j < len(self.tokens) and self.tokens[j].kind is TokenKind.WORD:
            return self.tokens[j].value
        return None

    def at(self, *words: str) -> bool:
        return all(self.word(k) == w for k, w in enumerate(words))

    def expect(self, *words: str) -> None:
        if not self.at(*words):
            raise _Stuck(self.i, " ".join(words))
        self.i += len(words)

    def span(self, start: int) -> tuple[int, int]:
        return self.tokens[start].span[0], self.tokens[self.i - 1].span[1]

    def binary(self, start: int, op: str, left: Expr, right: Expr, word: str) -> BinaryOp:
        return BinaryOp(self.line, op, left, right, word, span=self.span(start))

    # Each level reads the levels that come before it in maths order.

    def whole(self) -> Expr:
        expr = self.join()
        if self.i != len(self.tokens):
            raise _Stuck(self.i)
        return expr

    def join(self) -> Expr:
        start, left = self.i, self.sum()
        while self.at("joined", "with"):
            self.i += 2
            left = self.binary(start, "join", left, self.sum(), "joined with")
        return left

    def sum(self) -> Expr:
        start, left = self.i, self.product()
        while (w := self.word()) in ("plus", "minus"):
            self.i += 1
            left = self.binary(start, w, left, self.product(), w)
        return left

    def product(self) -> Expr:
        start, left = self.i, self.unary()
        while True:
            if self.at("times"):
                self.i += 1
                left = self.binary(start, "times", left, self.unary(), "times")
            elif self.at("divided", "by"):
                self.i += 2
                left = self.binary(start, "divide", left, self.unary(), "divided by")
            else:
                return left

    def unary(self) -> Expr:
        start = self.i
        if self.at("minus"):
            self.i += 1
            operand = self.unary()
            return Negate(self.line, operand, span=self.span(start))
        return self.primary()

    def primary(self) -> Expr:
        start = self.i
        if self.i >= len(self.tokens):
            raise _Stuck(self.i, "a value")
        token = self.tokens[self.i]
        self.i += 1
        match token.kind:
            case TokenKind.TEXT:
                return TextLiteral(self.line, token.value, span=token.span)
            case TokenKind.NUMBER:
                return NumberLiteral(self.line, token.value, span=token.span)
            case TokenKind.LEFT_BRACKET:
                inner = self.join()
                if self.i >= len(self.tokens) or self.tokens[self.i].kind is not TokenKind.RIGHT_BRACKET:
                    raise _Stuck(self.i, ")")
                self.i += 1
                inner.span = self.span(start)
                return inner
            case TokenKind.WORD if token.value == "the" and self.at("sum", "of"):
                self.i += 2
                left = self.sum()
                self.expect("and")
                return self.binary(start, "plus", left, self.sum(), "the sum of")
            case TokenKind.WORD if token.value == "the" and self.at("remainder", "of"):
                self.i += 2
                left = self.unary()
                self.expect("divided", "by")
                return self.binary(start, "remainder", left, self.unary(), "the remainder of")
            case TokenKind.WORD if token.value == "the" and self.word() is not None:
                name = self.tokens[self.i]  # 'the result' means the name 'result'
                self.i += 1
                return NameRef(self.line, name.value, span=self.span(start))
            case TokenKind.WORD:
                return NameRef(self.line, token.value, span=token.span)
        raise _Stuck(start)


def read_value(tokens: list[Token], line: SourceLine) -> Expr:
    """Read the tokens a sentence's {value} slot captured."""
    parser = _Parser(tokens, line)
    try:
        return parser.whole()
    except _Stuck as stuck:
        raise _explain(tokens, line, stuck) from None


def _explain(tokens: list[Token], line: SourceLine, stuck: _Stuck) -> AlankarError:
    span = (tokens[0].span[0], tokens[-1].span[1])
    written = line.span(tokens)
    has_maths = any(t.kind is TokenKind.WORD and t.value in OPERATOR_WORDS for t in tokens) or \
        any(t.kind in (TokenKind.LEFT_BRACKET, TokenKind.RIGHT_BRACKET) for t in tokens)

    if has_maths and stuck.at >= len(tokens) and stuck.missing == ")":
        return AlankarError(
            "A round bracket is opened but never closed.",
            at=line, why="Every ( needs a ) after the maths it groups.",
            fix="Add a ) where the group ends.", span=span,
        )
    if has_maths and stuck.at >= len(tokens):
        last = tokens[-1].text
        return AlankarError(
            f"Something is missing after '{last}'.",
            at=line, why=f"'{last}' needs a value after it.",
            fix=f"Put a number or a name after '{last}', for example '{written} 1'.",
            span=(tokens[-1].span[0], tokens[-1].span[1]),
        )
    if has_maths and stuck.missing:
        found = tokens[stuck.at]
        return AlankarError(
            f"I expected '{stuck.missing}' before '{found.text}'.",
            at=line, why="This maths is written in a fixed order of words.",
            fix=_shape_hint(tokens), span=found.span,
        )
    if has_maths:
        found = tokens[stuck.at]
        return AlankarError(
            f"I can't work out the value '{written}'.",
            at=line, why=f"I got stuck at '{found.text}'. Maths goes between numbers, names or text, "
                         "for example 'a plus b' or 'price times 2'.",
            fix="Check for a missing or extra word.", span=found.span,
        )
    quoted = '"' + written.replace('"', "") + '"'
    return AlankarError(
        f"I can't work out the value '{written}'.",
        at=line,
        why="A value must be text in double quotes, a number, or a name.",
        fix=f"If you meant these words to be shown as they are, put them in double quotes: {quoted}.",
        span=span,
        fixes=[Fix(f"Put {quoted} in double quotes", quoted)],
    )


def _shape_hint(tokens: list[Token]) -> str:
    words = [t.value for t in tokens if t.kind is TokenKind.WORD]
    if "sum" in words:
        return "Write it as 'the sum of a and b'."
    if "remainder" in words:
        return "Write it as 'the remainder of a divided by b'."
    if "divided" in words:
        return "Write it as 'a divided by b'."
    if "joined" in words:
        return "Write it as 'a joined with b'."
    return "Check the order of the words."

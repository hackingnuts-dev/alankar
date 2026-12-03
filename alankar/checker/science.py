"""Checking the science and mathematics pillar's sentence and values (alankar/bridges/science/pillar.py:
OPERATIONS): each is given values of the kinds its operation takes. Arithmetic with an expression on either side
is algebra, and makes an expression."""

from __future__ import annotations

from ..bridges.science.pillar import ALGEBRA, EXPRESSION, NUMBER, OPERATIONS, SYMBOL
from ..errors import AlankarError
from ..kinds import Kind
from ..reader.tree import Compare

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_SAID = {ALGEBRA: "an expression or a number", NUMBER: "a number", SYMBOL: "a symbol (such as x)"}
_HOW = {"an expression or a number": "Make symbols with 'use the symbols x and y', then write an expression such "
                                     "as 'x squared plus 1'.",
        "a satellite": "Make one from its two-line elements: 'iss is a satellite from tle'.",
        "a place": "Make one with 'here is a place at latitude 51.48 and longitude 0'."}


def not_exact(checker, line, span, words: str) -> None:
    if checker.exact:
        raise AlankarError(f"'{words}' can't be used with exact decimals.", at=line,
                           why="Algebra and astronomy work with their own numbers (fractions, and ordinary "
                               "decimals); 'use exact decimals' keeps every decimal in this program exact.",
                           fix="Leave out 'use exact decimals'.", span=span)


def is_algebra(checker, expr) -> bool:
    """Is this value an expression (so arithmetic with it is algebra)?"""
    try:
        return checker.kind_of(expr) == EXPRESSION
    except AlankarError:
        return False


def check_values(checker, op: str, values: list, line, span) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    not_exact(checker, line, span, operation.words)
    for value, wanted in zip(values, operation.takes):
        if value is None:  # (left out: only a symbol can be)
            continue
        given = checker.kind_of(value)
        if wanted is ALGEBRA:
            fits = given == EXPRESSION or given in NUMBERS
        elif wanted is SYMBOL:
            fits = given == EXPRESSION
        elif wanted is NUMBER:
            fits = given in NUMBERS
        else:
            fits = given == wanted
        if fits:
            continue
        written = line.text_at(value.span)
        wants = _SAID.get(wanted) or a(wanted)
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{written}' is {a(given)}.", at=line,
                           why=_HOW.get(wants, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    if expr.op == "solutions":
        equation = expr.values[0]
        if isinstance(equation, Compare):
            if equation.op != "is":
                raise AlankarError(f"'the solutions of' needs an equation, with 'is' between its two sides, but this "
                                   f"has '{equation.word}'.", at=expr.line,
                                   fix="Write it as an equation: 'the solutions of x squared is 2'.",
                                   span=equation.span)
            check_values(checker, "solutions", [equation.left, equation.right, expr.values[1]], expr.line, expr.span)
            if not (is_algebra(checker, equation.left) or is_algebra(checker, equation.right)):
                raise _no_symbol(expr)
        else:
            check_values(checker, "solutions", [equation, equation, expr.values[1]], expr.line, expr.span)
            if not is_algebra(checker, equation):
                raise _no_symbol(expr)
        return OPERATIONS["solutions"].gives
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    return OPERATIONS[expr.op].gives


def _no_symbol(expr):
    return AlankarError("'the solutions of' needs an equation with a symbol in it, such as x.", at=expr.line,
                        why="Only an equation with something unknown in it has solutions to find.",
                        fix="Make a symbol with 'use the symbol x', then write 'the solutions of x squared is 2'.",
                        span=expr.span)


def check_symbols(checker, sentence) -> None:
    """'use the symbols x and y': each name is an expression from now on."""
    not_exact(checker, sentence.line, None, "use the symbols")
    for name, span in sentence.names:
        checker.give(name, EXPRESSION, sentence.line, span)
        checker.something.add(name)
        checker._asked.discard(name)


def arithmetic(checker, expr) -> None:
    """a plus b, ... with an expression on either side: both must be expressions or numbers."""
    for side in (expr.left, expr.right):
        kind = checker.kind_of(side)
        if kind != EXPRESSION and kind not in NUMBERS:
            from .checker import a
            raise AlankarError(f"In algebra, '{expr.word}' needs an expression or a number on each side, but "
                               f"'{expr.line.text_at(side.span)}' is {a(kind)}.", at=expr.line,
                               fix="Use expressions and numbers only.", span=side.span)
    not_exact(checker, expr.line, expr.span, expr.word)
    expr.kind = EXPRESSION


def maths_function(checker, expr) -> None:
    """'the square root of x', 'the sine of x radians', ... of an expression."""
    from ..bridges.science.pillar import FUNCTIONS
    words = {"sqrt": "the square root of", "abs": "the absolute value of", "sin": "the sine of",
             "cos": "the cosine of", "tan": "the tangent of", "ln": "the natural logarithm of",
             "log10": "the logarithm of"}[expr.name]
    if expr.name not in FUNCTIONS:
        raise AlankarError(f"'{words}' can't be taken of an expression.", at=expr.line,
                           why="Algebra here has square roots, sines, cosines, tangents and logarithms.",
                           fix="Work out the value first: 'the absolute value of (the value of f)'.", span=expr.span)
    if expr.name in ("sin", "cos", "tan") and not expr.radians:
        raise AlankarError(f"In algebra, angles are in radians, so write '{words} "
                           f"{expr.line.text_at(expr.operand.span)} radians'.", at=expr.line,
                           why="Without 'radians', a sine is of degrees; derivatives and integrals need radians.",
                           fix="Add 'radians' after the angle.", span=expr.span)
    not_exact(checker, expr.line, expr.span, words)
    expr.kind = EXPRESSION


def compare(checker, expr) -> None:
    """'f is g' with an expression: are they equal once multiplied out?"""
    if expr.op not in ("is", "is not"):
        raise AlankarError(f"I can't tell whether one expression '{expr.word}' another.", at=expr.line,
                           why="Expressions are only compared with 'is' and 'is not' (equal once multiplied out). "
                               "To find where they are equal, use 'the solutions of'.",
                           fix="Compare their values instead: 'the value of f is more than 2'.", span=expr.span)
    arithmetic_sides = [checker.kind_of(side) for side in (expr.left, expr.right)]
    for side, kind in zip((expr.left, expr.right), arithmetic_sides):
        if kind != EXPRESSION and kind not in NUMBERS:
            from .checker import a
            raise AlankarError(f"An expression can only be compared with another or with a number, but "
                               f"'{expr.line.text_at(side.span)}' is {a(kind)}.", at=expr.line,
                               fix="Compare it with an expression or a number.", span=side.span)

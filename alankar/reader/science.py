"""Reader, the science and mathematics pillar: its sentence ('use the symbols x and y', see patterns/core.patterns:
'symbols') and its values.

    the derivative of f                         the derivative of f with respect to x
    the integral of f                           the integral of f with respect to x from 0 to 1
    the solutions of x squared is 2             the solutions of f for x
    the value of f
    f expanded      f factored      f where x is 2 and y is 3
    the speed of light, the gravitational constant, ...          (physics constants: decimal numbers, in SI units)
    a satellite from tle                        a satellite from line1 and line2
    a place at latitude 51.48 and longitude 0 and height 46
    where iss is at "2026-12-02 18:00:00"       where iss is in the sky from here at "..."
    where the sun is in the sky from here at "..."
    where iss is in space 360 minutes after its epoch
    the passes of iss over here from "2026-12-02" to "2026-12-04" above 10 degrees
"""

from __future__ import annotations

from .lexer import SourceLine, TokenKind
from .tree import NumberLiteral, ScienceValue, UseSymbols

# Physics constants, in SI units: CODATA 2022 (the exact ones exact since the SI's 2019 definitions), and the
# IAU's astronomical unit and the Julian light year.
CONSTANTS = [
    (("speed", "of", "light"), 299792458.0, "metres a second"),
    (("gravitational", "constant"), 6.67430e-11, "cubic metres per kilogram per second squared"),
    (("reduced", "planck", "constant"), 1.054571817e-34, "joule seconds"),
    (("planck", "constant"), 6.62607015e-34, "joule seconds"),
    (("boltzmann", "constant"), 1.380649e-23, "joules per kelvin"),
    (("avogadro", "constant"), 6.02214076e23, "per mole"),
    (("gas", "constant"), 8.31446261815324, "joules per mole per kelvin"),
    (("elementary", "charge"), 1.602176634e-19, "coulombs"),
    (("electron", "mass"), 9.1093837139e-31, "kilograms"),
    (("proton", "mass"), 1.67262192595e-27, "kilograms"),
    (("neutron", "mass"), 1.67492750056e-27, "kilograms"),
    (("stefan", "boltzmann", "constant"), 5.670374419e-8, "watts per square metre per kelvin to the fourth"),
    (("vacuum", "permittivity"), 8.8541878188e-12, "farads per metre"),
    (("vacuum", "permeability"), 1.25663706127e-6, "newtons per ampere squared"),
    (("fine", "structure", "constant"), 7.2973525643e-3, "(no units)"),
    (("standard", "gravity"), 9.80665, "metres a second squared"),
    (("astronomical", "unit"), 149597870700.0, "metres"),
    (("light", "year"), 9460730472580800.0, "metres"),
]


def build_symbols(line: SourceLine, captured, patterns):
    from .matcher import read_names
    tokens = captured.get("names") or captured["name"]
    return UseSymbols(line, read_names(tokens, line))


BUILDERS = {"symbols": build_symbols}


def science_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    line = parser.line
    if parser.at("the"):
        for words, value, _ in CONSTANTS:
            if parser.at("the", *words):
                parser.i += 1 + len(words)
                return NumberLiteral(line, value, span=parser.span(start))
        if parser.at("the", "derivative", "of"):
            parser.i += 3
            f = parser.sum()  # (all of 'x squared plus 1', as it is said)
            return ScienceValue(line, "derivative", [f, _respect(parser)], span=parser.span(start))
        if parser.at("the", "integral", "of"):
            parser.i += 3
            f = parser.sum()
            symbol = _respect(parser)
            if parser.at("from"):
                parser.i += 1
                low = parser.sum()
                parser.expect("to")
                high = parser.sum()
                return ScienceValue(line, "integral between", [f, symbol, low, high], span=parser.span(start))
            return ScienceValue(line, "integral", [f, symbol], span=parser.span(start))
        if parser.at("the", "solutions", "of"):
            parser.i += 3
            parser.in_solutions += 1
            try:
                equation = parser.comparison()
            finally:
                parser.in_solutions -= 1
            symbol = None
            if parser.at("for"):
                parser.i += 1
                symbol = parser.unary()
            return ScienceValue(line, "solutions", [equation, symbol], span=parser.span(start))
        if parser.at("the", "value", "of"):
            parser.i += 3
            operand_start = parser.i
            operand = parser.unary()
            while (changed := science_after(parser, operand_start, operand)) is not None:
                operand = changed  # the value of f where x is 2: f's value there
            return ScienceValue(line, "value", [operand], span=parser.span(start))
        if parser.at("the", "passes", "of"):
            parser.i += 3
            satellite = parser.unary()
            parser.expect("over")
            place = parser.unary()
            parser.expect("from")
            low = parser.sum()
            parser.expect("to")
            high = parser.sum()
            above = NumberLiteral(line, 0.0, span=parser.span(start))
            if parser.at("above"):
                parser.i += 1
                above = parser.sum()
                if parser.at("degrees") or parser.at("degree"):
                    parser.i += 1
            return ScienceValue(line, "passes", [satellite, place, low, high, above], span=parser.span(start))
        return None
    if parser.at("a", "satellite", "from"):
        parser.i += 3
        first = parser.sum()
        if parser.at("and"):
            parser.i += 1
            return ScienceValue(line, "satellite from lines", [first, parser.sum()], span=parser.span(start))
        return ScienceValue(line, "satellite", [first], span=parser.span(start))
    if parser.at("a", "place", "at", "latitude"):
        parser.i += 4
        latitude = parser.sum()
        parser.expect("and", "longitude")
        longitude = parser.sum()
        height = NumberLiteral(line, 0.0, span=parser.span(start))
        if parser.at("and", "height"):
            parser.i += 2
            height = parser.sum()
        return ScienceValue(line, "place", [latitude, longitude, height], span=parser.span(start))
    if parser.at("where") and not parser.at("where", "networks") and any(
            t.kind is TokenKind.WORD and t.value == "is" for t in parser.tokens[parser.i + 2:]):
        return _where(parser, start)  # (a name called where, on its own, is just a name)
    return None


def _respect(parser):
    """'with respect to x' (or nothing: None)."""
    if parser.at("with", "respect", "to"):
        parser.i += 3
        return parser.unary()
    return None


def _where(parser, start: int):
    """'where iss is at T', 'where iss is in the sky from here at T', 'where the sun is in the sky from here at T',
    'where iss is in space 360 minutes after its epoch'."""
    line = parser.line
    parser.i += 1
    sun = parser.at("the", "sun", "is")
    if sun:
        parser.i += 2
    else:
        thing = parser.unary()
    parser.expect("is")
    if parser.at("in", "the", "sky", "from"):
        parser.i += 4
        place = parser.unary()
        parser.expect("at")
        when = parser.sum()
        if sun:
            return ScienceValue(line, "sun", [place, when], span=parser.span(start))
        return ScienceValue(line, "sky", [thing, place, when], span=parser.span(start))
    if not sun and parser.at("in", "space"):
        parser.i += 2
        minutes = parser.sum()
        parser.expect("minutes", "after", "its", "epoch")
        return ScienceValue(line, "state", [thing, minutes], span=parser.span(start))
    if sun:
        parser.expect("in", "the", "sky", "from")
    parser.expect("at")
    return ScienceValue(line, "where", [thing, parser.sum()], span=parser.span(start))


def science_after(parser, start: int, value):
    """Words after a value that change it, or None: 'f expanded', 'f factored', 'f where x is 2 and y is 3'."""
    line = parser.line
    if parser.at("expanded"):
        parser.i += 1
        return ScienceValue(line, "expand", [value], span=parser.span(start))
    if parser.at("factored"):
        parser.i += 1
        return ScienceValue(line, "factor", [value], span=parser.span(start))
    if parser.at("where") and parser.i + 2 < len(parser.tokens) and parser.word(2) == "is":
        while True:
            parser.i += 1
            symbol = parser.primary()
            parser.expect("is")
            given = parser.sum()
            value = ScienceValue(line, "where symbol", [value, symbol, given], span=parser.span(start))
            if not (parser.at("and") and parser.i + 2 < len(parser.tokens) and parser.word(2) == "is"
                    and parser.tokens[parser.i + 1].kind is TokenKind.WORD):
                return value
    return None

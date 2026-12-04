"""The science and mathematics pillar's kinds of value and operations, and the bridge function each becomes.

    use the symbols x and y                     each an expression standing for itself
    f is x squared plus 3 times x minus 4       an expression (a number and an expression make one too)
    f expanded, f factored, f where x is 2, the value of f
    the derivative of f, the integral of f (from 0 to 1), the solutions of f is 0
    iss is a satellite from tle                 here is a place at latitude 51.48 and longitude 0
    where iss is at T, where iss is in the sky from here at T, where the sun is in the sky from here at T
    the passes of iss over here from T to T2 above 10 degrees

Each is one call into the bridge (science_bridge.c, astronomy.cpp), all with the shape of a bridge call, as the AI
pillar's are, so the checker, the translator and the back end each need one rule for all of them.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, OutsideKind, RecordKind
from ..outside import register_text

EXPRESSION = OutsideKind("expression", "an expression")
SATELLITE = OutsideKind("satellite", "a satellite")
PLACE = RecordKind("place", (("latitude", Kind.DECIMAL), ("longitude", Kind.DECIMAL), ("height", Kind.DECIMAL),
                             ("name", Kind.TEXT)))  # (the maps pillar's places too: alankar/bridges/maps)
GROUND = RecordKind("ground position", (("latitude", Kind.DECIMAL), ("longitude", Kind.DECIMAL),
                                        ("height", Kind.DECIMAL)))
SKY = RecordKind("sky position", (("azimuth", Kind.DECIMAL), ("elevation", Kind.DECIMAL), ("distance", Kind.DECIMAL),
                                  ("sunlit", Kind.YES_NO)))
PASS = RecordKind("pass", (("rises", Kind.TEXT), ("highest", Kind.TEXT), ("sets", Kind.TEXT),
                           ("elevation", Kind.DECIMAL), ("azimuth", Kind.DECIMAL), ("rise azimuth", Kind.DECIMAL),
                           ("set azimuth", Kind.DECIMAL), ("visible", Kind.YES_NO)))
RECORDS = (PLACE, GROUND, SKY, PASS)

register_text("expression", "alk_sci_text")
register_text("satellite", "alk_sat_text")

ALGEBRA = "algebra"   # takes: an expression, or a number (made into one)
NUMBER = "number"     # takes: a whole or decimal number (given to the bridge as a decimal)
SYMBOL = "symbol"     # takes: an expression that is a symbol, or nothing (left out: the expression's one symbol)


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be: a kind, or ALGEBRA, NUMBER or SYMBOL
    gives: object        # the kind of its answer
    words: str           # how it is written, for messages


OPERATIONS = {
    "symbol": Operation("alk_sci_symbol", (Kind.TEXT,), EXPRESSION, "use the symbols"),
    "whole": Operation("alk_sci_whole", (Kind.WHOLE,), EXPRESSION, "a number in algebra"),
    "decimal": Operation("alk_sci_decimal", (Kind.DECIMAL,), EXPRESSION, "a number in algebra"),
    "arithmetic": Operation("alk_sci_arithmetic", (ALGEBRA, ALGEBRA, Kind.WHOLE), EXPRESSION, "algebra"),
    "negate": Operation("alk_sci_negate", (ALGEBRA,), EXPRESSION, "minus"),
    "function": Operation("alk_sci_function", (ALGEBRA, Kind.WHOLE), EXPRESSION, "a function"),
    "expand": Operation("alk_sci_expand", (ALGEBRA,), EXPRESSION, "expanded"),
    "factor": Operation("alk_sci_factor", (ALGEBRA,), EXPRESSION, "factored"),
    "where symbol": Operation("alk_sci_where", (ALGEBRA, SYMBOL, ALGEBRA), EXPRESSION, "where"),
    "value": Operation("alk_sci_value", (ALGEBRA,), Kind.DECIMAL, "the value of"),
    "same": Operation("alk_sci_same", (ALGEBRA, ALGEBRA), Kind.YES_NO, "is"),
    "derivative": Operation("alk_sci_derivative", (ALGEBRA, SYMBOL), EXPRESSION, "the derivative of"),
    "integral": Operation("alk_sci_integral", (ALGEBRA, SYMBOL), EXPRESSION, "the integral of"),
    "integral between": Operation("alk_sci_integral_between", (ALGEBRA, SYMBOL, ALGEBRA, ALGEBRA), EXPRESSION,
                                  "the integral of ... from ... to"),
    "solutions": Operation("alk_sci_solutions", (ALGEBRA, ALGEBRA, SYMBOL), ListKind(EXPRESSION),
                           "the solutions of"),
    "satellite": Operation("alk_sat_from", (Kind.TEXT,), SATELLITE, "a satellite from"),
    "satellite from lines": Operation("alk_sat_from_lines", (Kind.TEXT, Kind.TEXT), SATELLITE, "a satellite from"),
    "place": Operation("alk_sat_place", (NUMBER, NUMBER, NUMBER), PLACE, "a place at latitude"),
    "where": Operation("alk_sat_where", (SATELLITE, Kind.TEXT), GROUND, "where ... is at"),
    "sky": Operation("alk_sat_sky", (SATELLITE, PLACE, Kind.TEXT), SKY, "where ... is in the sky from"),
    "sun": Operation("alk_sat_sun", (PLACE, Kind.TEXT), SKY, "where the sun is in the sky from"),
    "state": Operation("alk_sat_state", (SATELLITE, NUMBER), ListKind(Kind.DECIMAL), "where ... is in space"),
    "passes": Operation("alk_sat_passes", (SATELLITE, PLACE, Kind.TEXT, Kind.TEXT, NUMBER), ListKind(PASS),
                        "the passes of"),
}

# 'the sine of x radians' and so on, with an expression: the bridge's number for each
FUNCTIONS = {"sin": 0, "cos": 1, "tan": 2, "ln": 4, "sqrt": 5, "log10": 6}
ARITHMETIC = {"plus": 0, "minus": 1, "times": 2, "divide": 3, "power": 4}


def first_science_line(sentences):
    """The first line that uses the pillar (in taught sentences too), or None."""
    from ...checker.checker import _every_node
    from ...reader.tree import ScienceValue, Teach, UseSymbols
    for node in _every_node(sentences):
        if isinstance(node, (ScienceValue, UseSymbols)):
            return node.line
    for sentence in sentences:
        if isinstance(sentence, Teach) and (line := first_science_line(sentence.body)) is not None:
            return line
    return None


def uses_science(sentences) -> bool:
    return first_science_line(sentences) is not None

"""Reading the maps and location pillar's values (alankar/bridges/maps/pillar.py).

    a place "Home" at latitude 51.5 and longitude minus 0.12      the place "Paris"
    the distance from a to b (in miles)                            the route from a to b
    the places in "walk.gpx"                                       the route in "walk.gpx"

('a place at latitude ...', with no name, is the science pillar's; 'the distance from X, Y to X, Y on scan' is the
healthcare pillar's: both are left to them. 'show trip in a window' and 'save trip to "trip.gpx"' are the general
sentences, made this pillar's by the checker when given a place, places or a route.)"""

from __future__ import annotations

from .lexer import TokenKind
from .tree import MapValue, NumberLiteral


def map_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    if parser.at("a", "place") and parser.i + 2 < len(parser.tokens) and parser.word(2) != "at":
        saved = parser.i
        parser.i += 2
        name = parser.power()
        if not parser.at("at", "latitude"):
            parser.i = saved
            return None
        parser.i += 2
        latitude = parser.sum()
        parser.expect("and", "longitude")
        longitude = parser.sum()
        return MapValue(line, "place", [name, latitude, longitude], span=parser.span(start))
    if parser.word() != "the":
        return None
    if parser.at("the", "place") and parser.i + 2 < len(parser.tokens) and parser.word(2) not in ("at", "of", "in"):
        parser.i += 2
        return MapValue(line, "find", [parser.power()], span=parser.span(start))
    if parser.at("the", "distance", "from"):
        saved = parser.i
        parser.i += 3
        first = parser.power()
        here = parser.tokens[parser.i] if parser.i < len(parser.tokens) else None
        if here is None or here.kind is TokenKind.COMMA or not parser.at("to"):
            parser.i = saved  # (the distance from 10, 20 to 30, 40 on scan: the healthcare pillar's)
            return None
        parser.i += 1
        second = parser.power()
        miles = 0
        if parser.at("in", "miles"):
            parser.i += 2
            miles = 1
        elif parser.at("in", "kilometres") or parser.at("in", "kilometers"):
            parser.i += 2
        unit = NumberLiteral(line, miles, span=parser.span(start), written=str(miles))
        return MapValue(line, "distance", [first, second, unit], span=parser.span(start))
    if parser.at("the", "route", "from"):
        parser.i += 3
        first = parser.power()
        parser.expect("to")
        return MapValue(line, "route", [first, parser.power()], span=parser.span(start))
    if parser.at("the", "route", "in"):
        parser.i += 3
        return MapValue(line, "route in", [parser.file_name()], span=parser.span(start))
    if parser.at("the", "places", "in"):
        parser.i += 3
        return MapValue(line, "places in", [parser.file_name()], span=parser.span(start))
    return None

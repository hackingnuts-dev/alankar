"""Reading the healthcare pillar's values (alankar/bridges/healthcare/pillar.py).

    a heart signal from F
    a made up heart signal of N beats a minute for S seconds      (and 'with an early beat every K beats')
    the beats in X          the irregular beats in X          the heart rate of X          the marked beats in X

'the part of X from A to B seconds' is the signals pillar's (the checker makes it this pillar's when X is a heart
signal), and so are 'show X in a window' (the design pillar's) and 'save X to F' (the AI pillar's)."""

from __future__ import annotations

from .tree import HealthValue, NumberLiteral


def _number(parser):
    return parser.power()


def health_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    if parser.at("a", "heart", "signal", "from"):
        parser.i += 4
        return HealthValue(line, "load", [parser.file_name()], span=parser.span(start))
    if parser.at("a", "made", "up", "heart", "signal", "of"):
        parser.i += 6
        bpm = _number(parser)
        parser.expect("beats")
        parser.expect("a")
        parser.expect("minute")
        parser.expect("for")
        seconds = _number(parser)
        if parser.word() not in ("seconds", "second"):
            parser.expect("seconds")
        parser.i += 1
        every = NumberLiteral(line, 0, span=parser.span(start), written="0")
        if parser.at("with", "an", "early", "beat", "every"):
            parser.i += 5
            every = _number(parser)
            if parser.word() not in ("beats", "beat"):
                parser.expect("beats")
            parser.i += 1
        return HealthValue(line, "made up", [bpm, seconds, every], span=parser.span(start))
    if parser.at("the", "beats", "in"):
        parser.i += 3
        return HealthValue(line, "beats", [_number(parser)], span=parser.span(start))
    if parser.at("the", "irregular", "beats", "in"):
        parser.i += 4
        return HealthValue(line, "irregular", [_number(parser)], span=parser.span(start))
    if parser.at("the", "marked", "beats", "in"):
        parser.i += 4
        return HealthValue(line, "marked", [_number(parser)], span=parser.span(start))
    if parser.at("the", "heart", "rate", "of"):
        parser.i += 4
        return HealthValue(line, "rate", [_number(parser)], span=parser.span(start))
    return None

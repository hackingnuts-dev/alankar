"""Reading the healthcare pillar's values (alankar/bridges/healthcare/pillar.py).

    a heart signal from F
    a made up heart signal of N beats a minute for S seconds      (and 'with an early beat every K beats')
    the beats in X          the irregular beats in X          the heart rate of X          the marked beats in X

'the part of X from A to B seconds' is the signals pillar's (the checker makes it this pillar's when X is a heart
signal), and so are 'show X in a window' (the design pillar's) and 'save X to F' (the AI pillar's).

Scans:

    a scan from F           a made up scan of N slices           the sample scan
    S with lung contrast    (bone, soft tissue, brain)           S with contrast from A to B
    the value at X, Y on slice N of S                            the distance from X, Y to X, Y on S
    the marks on S

and the sentences 'mark X, Y on slice N of S as "label"' and 'save slice N of S to F' (build_scan)."""

from __future__ import annotations

from ..errors import AlankarError
from .lexer import TokenKind
from .tree import HealthStep, HealthValue, NameRef, NumberLiteral, TextLiteral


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
    if parser.at("a", "scan", "from"):
        parser.i += 3
        return HealthValue(line, "scan load", [parser.file_name()], span=parser.span(start))
    if parser.at("a", "made", "up", "scan", "of"):
        parser.i += 5
        slices = _number(parser)
        if parser.word() not in ("slices", "slice"):
            parser.expect("slices")
        parser.i += 1
        return HealthValue(line, "scan made up", [slices], span=parser.span(start))
    if parser.at("the", "sample", "scan"):
        parser.i += 3
        return HealthValue(line, "sample scan", [], span=parser.span(start))
    if parser.at("the", "value", "at"):
        parser.i += 3
        x, y = _point(parser)
        parser.expect("on", "slice")
        slice_number = _number(parser)
        parser.expect("of")
        return HealthValue(line, "scan value", [_number(parser), x, y, slice_number], span=parser.span(start))
    if parser.at("the", "distance", "from"):
        parser.i += 3
        x1, y1 = _point(parser)
        parser.expect("to")
        x2, y2 = _point(parser)
        parser.expect("on")
        return HealthValue(line, "scan distance", [_number(parser), x1, y1, x2, y2], span=parser.span(start))
    if parser.at("the", "marks", "on"):
        parser.i += 3
        return HealthValue(line, "scan marks", [_number(parser)], span=parser.span(start))
    contrast = _contrast(parser, start)
    if contrast is not None:
        return contrast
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


def _point(parser):
    """x, y: two numbers with a comma between."""
    x = _number(parser)
    if parser.i >= len(parser.tokens) or parser.tokens[parser.i].kind is not TokenKind.COMMA:
        parser.expect(",")
    parser.i += 1
    return x, _number(parser)


def _contrast(parser, start: int):
    """'scan with lung contrast', 'scan with soft tissue contrast', 'scan with contrast from minus 160 to 240' (the
    scan is a name)."""
    from ..bridges.healthcare.pillar import CONTRASTS
    line = parser.line
    if parser.i >= len(parser.tokens) or parser.tokens[parser.i].kind is not TokenKind.WORD or parser.word(1) != "with":
        return None
    name = parser.tokens[parser.i]
    if parser.at(name.value, "with", "contrast", "from"):
        parser.i += 4
        scan = NameRef(line, name.value, span=name.span)
        low = parser.unary()
        parser.expect("to")
        high = parser.unary()
        return HealthValue(line, "scan range", [scan, low, high], span=parser.span(start))
    for preset in CONTRASTS:
        words = preset.split()
        if parser.at(name.value, "with", *words, "contrast"):
            parser.i += 3 + len(words)
            scan = NameRef(line, name.value, span=name.span)
            return HealthValue(line, "scan contrast", [scan, TextLiteral(line, preset, span=parser.span(start))],
                               span=parser.span(start))
    return None


def build_scan(line, captured, patterns) -> HealthStep:
    """'mark 120, 200 on slice 40 of scan as "a bead"' (mark {value} on slice {value} of {value} as {value}), and
    'save slice 40 of scan to "slice.png"' (save slice {value} of {value} to {file})."""
    from .robotics import _commas
    from .matcher import read_value
    if line.tokens[0].value == "mark":
        point = _commas(captured["value"])
        if len(point) != 2 or not all(point):
            raise AlankarError("A mark goes at a point: two numbers, across and down, with a comma between.",
                               at=line, fix='For example: mark 120, 200 on slice 40 of scan as "a bead"')
        return HealthStep(line, "scan mark", [read_value(captured["value3"], line), read_value(point[0], line),
                                              read_value(point[1], line), read_value(captured["value2"], line),
                                              read_value(captured["value4"], line)])
    from .matcher import read_file_name
    return HealthStep(line, "save slice", [read_value(captured["value2"], line), read_value(captured["value"], line),
                                           read_file_name(captured["file"], line)])


BUILDERS = {"scan": build_scan}

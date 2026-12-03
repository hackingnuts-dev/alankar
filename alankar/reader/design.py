"""Reader, the design and 3D pillar: its values (alankar/bridges/design/pillar.py).

    a box 10 by 20 by 5 millimetres             a cube of side 10 millimetres
    a cylinder of radius 3 and height 10 millimetres          (or 'of diameter 6 and height 10')
    a sphere of radius 5 millimetres                          (or 'of diameter 10')
    a cone of radius 5 and height 10 millimetres              ('and top radius 2': cut off flat)
    the volume of part, the surface area of part, the width of part, the depth of part, the height of part

Lengths are millimetres. A length written with a unit is made millimetres as it is read: '2 centimetres' is 20, '1
inch' is 25.4. In a shape, a unit at the end covers the lengths before it that have none: 'a box 1 by 2 by 3
centimetres' is 10 by 20 by 30 millimetres.
"""

from __future__ import annotations

from ..bridges.design.pillar import MEASURES, UNITS
from .lexer import TokenKind
from .tree import BinaryOp, DesignValue, NumberLiteral

# Words after a value that may change it (values.py asks design_after only at these).
DESIGN_WORDS = frozenset(UNITS)


def in_millimetres(parser, value, unit: float):
    """The value, made millimetres from this unit (as 'value times 10' for centimetres)."""
    if unit == 1.0:
        return value
    if isinstance(value, NumberLiteral) and isinstance(value.value, (int, float)):
        made = value.value * unit
        return NumberLiteral(parser.line, int(made) if float(made).is_integer() and isinstance(value.value, int)
                             else made, span=value.span)
    return BinaryOp(parser.line, "times", value, NumberLiteral(parser.line, unit, span=value.span), "times",
                    span=value.span)


def unit_here(parser) -> float | None:
    """The unit written here (and moves past it), or None."""
    if parser.i < len(parser.tokens) and parser.tokens[parser.i].kind is TokenKind.WORD:
        unit = UNITS.get(parser.tokens[parser.i].value)
        if unit is not None:
            parser.i += 1
            return unit
    return None


def lengths(parser, *readers):
    """Read lengths one after another (each reader reads what comes before its length, then the length is read):
    each in millimetres, from its own unit, or the next one written after it, or none (millimetres already)."""
    read = []
    parser.in_lengths += 1
    try:
        for before in readers:
            before()
            value = parser.sum()
            read.append([value, unit_here(parser)])
    finally:
        parser.in_lengths -= 1
    later = 1.0
    for item in reversed(read):  # (a length with no unit takes the next one written)
        if item[1] is None:
            item[1] = later
        else:
            later = item[1]
    return [in_millimetres(parser, value, unit) for value, unit in read]


def design_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    line = parser.line
    nothing = lambda: None  # noqa: E731
    if parser.at("a", "box") and parser.i + 2 < len(parser.tokens):
        if parser.at("a", "box", "of") or parser.at("a", "box", "called") or parser.at("a", "box", "with") or not any(
                t.kind is TokenKind.WORD and t.value == "by" for t in parser.tokens[parser.i + 2:]):
            return None  # (a box of chocolates; 'a box with size 0' is a record whose kind is called box)
        parser.i += 2
        w, d, h = lengths(parser, nothing, lambda: parser.expect("by"), lambda: parser.expect("by"))
        return DesignValue(line, "box", [w, d, h], span=parser.span(start))
    if parser.at("a", "cube", "of", "side"):
        parser.i += 4
        [side] = lengths(parser, nothing)
        return DesignValue(line, "box", [side, side, side], span=parser.span(start))
    if parser.at("a", "cylinder", "of"):
        parser.i += 3
        radius, height = _round_part(parser, "and", "height")
        return DesignValue(line, "cylinder", [radius, height], span=parser.span(start))
    if parser.at("a", "sphere", "of"):
        parser.i += 3
        [radius] = _round_part(parser)
        return DesignValue(line, "sphere", [radius], span=parser.span(start))
    if parser.at("a", "cone", "of"):
        parser.i += 3
        radius, height = _round_part(parser, "and", "height")
        top = NumberLiteral(line, 0.0, span=parser.span(start))
        if parser.at("and", "top", "radius"):
            parser.i += 3
            [top] = lengths(parser, nothing)
        return DesignValue(line, "cone", [radius, top, height], span=parser.span(start))
    if parser.at("the", "overlap", "of"):
        parser.i += 3
        first = parser.unary()
        parser.expect("and")
        second = parser.unary()
        return DesignValue(line, "combine", [first, second, NumberLiteral(line, 2, span=parser.span(start))],
                           span=parser.span(start))
    if parser.at("the"):
        for words, (which, _) in sorted(MEASURES.items(), key=lambda m: -len(m[0])):
            if parser.at("the", *words.split(), "of"):
                parser.i += 2 + len(words.split())
                shape = parser.unary()
                return DesignValue(line, "measure", [shape, NumberLiteral(line, which, span=parser.span(start))],
                                   span=parser.span(start))
    return None


def _round_part(parser, *then):
    """'radius 3' or 'diameter 6' (its radius, 3), then, if words are given, those words and one more length:
    'radius 3 and height 10 centimetres'. A unit at the end covers both."""
    by_diameter = parser.at("diameter")
    if not (by_diameter or parser.at("radius")):
        parser.expect("radius")  # (says what was expected)
    readers = [lambda: setattr(parser, "i", parser.i + 1)]
    if then:
        readers.append(lambda: parser.expect(*then))
    found = lengths(parser, *readers)
    if by_diameter:
        found[0] = BinaryOp(parser.line, "divide", found[0], NumberLiteral(parser.line, 2, span=found[0].span),
                            "divided", span=found[0].span)
    return found


def design_after(parser, start: int, value):
    """Words after a value that change it, or None: '2 centimetres' (a length: in millimetres)."""
    if parser.in_lengths:
        return None
    unit = unit_here(parser)
    if unit is not None:
        return in_millimetres(parser, value, unit)
    return None


# --- sentences that change a shape: each is read as 'part is part with ...' -----------------------------------------

SIDES = {"top": 0, "bottom": 1, "front": 2, "back": 3, "left": 4, "right": 5}
EDGES = {"edges": 0, "top edges": 1, "bottom edges": 2, "vertical edges": 3}


def _changes(line, captured, op: str, values_after: list):
    """target is (target, given these): a Set, as 'add 5 to total' is."""
    from .matcher import _target
    from .tree import Set
    name, path, span, target = _target(captured["target"], line)
    whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
    return Set(line, name, span, DesignValue(line, op, [target, *values_after], span=whole), path=path)


def _value(line, captured, slot: str):
    from .matcher import read_value
    return read_value(captured[slot], line)


def _words(line, captured, known: dict, what: str):
    from ..errors import AlankarError
    tokens = captured["words"]
    said = " ".join(t.value for t in tokens)
    if said not in known:
        raise AlankarError(f"I don't know the {what} '{said}'.", at=line,
                           fix="Write " + ", ".join(f"'{k}'" for k in list(known)[:-1]) + f" or '{list(known)[-1]}'.",
                           span=(tokens[0].span[0], tokens[-1].span[1]))
    return NumberLiteral(line, known[said], span=(tokens[0].span[0], tokens[-1].span[1]))


def build_hole(line, captured, patterns):
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    size = _value(line, captured, "value")
    if words[4] == "diameter":
        size = BinaryOp(line, "divide", size, NumberLiteral(line, 2, span=size.span), "divided", span=size.span)
    deep = "into" in words  # (into ... at a depth; through: all the way)
    depth = _value(line, captured, "value2") if deep else NumberLiteral(line, 0.0, span=size.span)
    side = _words(line, captured, SIDES, "side")
    first = "value3" if deep else "value2"
    if first in captured:  # at x, y
        where = [NumberLiteral(line, 1, span=side.span), _value(line, captured, first),
                 _value(line, captured, "value4" if deep else "value3")]
    else:
        where = [NumberLiteral(line, 0, span=side.span), NumberLiteral(line, 0.0, span=side.span),
                 NumberLiteral(line, 0.0, span=side.span)]
    return _changes(line, captured, "hole", [size, depth, side, *where])


def build_carve(line, captured, patterns):
    return _changes(line, captured, "combine", [_value(line, captured, "value"), NumberLiteral(line, 1)])


def build_join(line, captured, patterns):
    return _changes(line, captured, "combine", [_value(line, captured, "value"), NumberLiteral(line, 0)])


def build_round(line, captured, patterns):
    bevel = line.tokens[0].value == "bevel"
    return _changes(line, captured, "round", [_value(line, captured, "value"), _words(line, captured, EDGES, "edges"),
                                              NumberLiteral(line, 1 if bevel else 0)])


BUILDERS = {"hole": build_hole, "carve": build_carve, "join": build_join, "round": build_round}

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
DESIGN_WORDS = frozenset(UNITS) | {"moved", "rotated", "scaled", "repeated", "extruded"}

AXES = {"x": 0, "y": 1, "z": 2}
# moved up by 5: which way each word goes, along x, y and z (forwards is away from you: y grows)
DIRECTIONS = {"up": (0, 0, 1), "down": (0, 0, -1), "left": (-1, 0, 0), "right": (1, 0, 0),
              "forwards": (0, 1, 0), "forward": (0, 1, 0), "backwards": (0, -1, 0), "backward": (0, -1, 0)}


def in_millimetres(parser, value, unit: float):
    """The value, made millimetres from this unit (as 'value times 10' for centimetres)."""
    return _scaled(parser.line, value, unit)


def _scaled(line, value, unit: float):
    if unit == 1.0:
        return value
    if isinstance(value, NumberLiteral) and isinstance(value.value, (int, float)):
        made = value.value * unit
        return NumberLiteral(line, int(made) if float(made).is_integer() and isinstance(value.value, int)
                             else made, span=value.span)
    return BinaryOp(line, "times", value, NumberLiteral(line, unit, span=value.span), "times", span=value.span)


def _signed(line, value, sign: int):
    """0, the value, or minus the value (for 'moved left by 5')."""
    if sign == 0:
        return NumberLiteral(line, 0, span=value.span)
    if sign > 0:
        return value
    return BinaryOp(line, "times", value, NumberLiteral(line, -1, span=value.span), "times", span=value.span)


def _axis(parser) -> NumberLiteral:
    """x, y or z (with 'the' before and 'axis' after it, or not): 0, 1 or 2."""
    from .values import _Stuck
    if parser.at("the"):
        parser.i += 1
    word = parser.word()
    if word not in AXES:
        raise _Stuck(parser.i, "x, y or z")
    token = parser.tokens[parser.i]
    parser.i += 1
    if parser.at("axis"):
        parser.i += 1
    return NumberLiteral(parser.line, AXES[word], span=token.span)


def design_change(parser, start: int, value):
    """part moved up by 5, moved by 1, 2, 3, rotated by 90 degrees around the z axis, scaled by 2, repeated 4 times
    10 apart along x, repeated 6 times around the z axis: a changed copy, or None."""
    from .values import _Stuck
    line = parser.line
    word = parser.word()
    back = parser.i
    parser.i += 1
    if word == "moved":
        if parser.word() in DIRECTIONS:
            way = DIRECTIONS[parser.word()]
            parser.i += 1
            [far] = lengths(parser, lambda: parser.expect("by"))
            moves = [_signed(line, far, sign) for sign in way]
        elif parser.at("by"):
            comma = lambda: _comma(parser)  # noqa: E731
            moves = lengths(parser, lambda: parser.expect("by"), comma, comma)
        else:
            parser.i = back
            return None
        return DesignValue(line, "move", [value, *moves], span=parser.span(start))
    if word == "rotated" and parser.at("by"):
        parser.i += 1
        angle = parser.sum()
        if parser.at("degrees") or parser.at("degree"):
            parser.i += 1
        if not (parser.at("around") or parser.at("about")):
            raise _Stuck(parser.i, "around the x, y or z axis")
        parser.i += 1
        return DesignValue(line, "rotate", [value, angle, _axis(parser)], span=parser.span(start))
    if word == "extruded" and parser.at("by"):
        [far] = lengths(parser, lambda: parser.expect("by"))
        return DesignValue(line, "extrude", [value, far], span=parser.span(start))
    if word == "scaled" and parser.at("by"):
        parser.i += 1
        return DesignValue(line, "scale", [value, parser.sum()], span=parser.span(start))
    if word == "repeated":
        count = parser.unary()  # (not 'times' as maths: 4 times 10 apart)
        parser.expect("times")
        if parser.at("around"):
            parser.i += 1
            return DesignValue(line, "repeat around", [value, count, _axis(parser)], span=parser.span(start))
        [gap] = lengths(parser, lambda: None)
        parser.expect("apart")
        parser.expect("along")
        return DesignValue(line, "repeat", [value, count, gap, _axis(parser)], span=parser.span(start))
    parser.i = back
    return None


def _comma(parser) -> None:
    from .values import _Stuck
    if parser.i < len(parser.tokens) and parser.tokens[parser.i].kind is TokenKind.COMMA:
        parser.i += 1
    elif parser.at("and"):
        parser.i += 1
    else:
        raise _Stuck(parser.i, "a comma")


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
        for k, before in enumerate(readers):
            before()
            # (the last length is no sum, so 'a box 100 by 100 by 5 minus pins' cuts pins from the box; a length that
            # is a sum goes in brackets there: 'a sphere of radius (r plus 1)')
            value = parser.sum() if k < len(readers) - 1 else parser.product()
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
    from .values import _Stuck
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
    if (parser.at("a", "naca") or parser.at("an", "naca")) and parser.i + 2 < len(parser.tokens):
        parser.i += 2
        code = parser.unary()  # (2412; 0012 is 12)
        if not (parser.at("aerofoil") or parser.at("airfoil")):
            raise _Stuck(parser.i, "aerofoil")
        parser.i += 1
        [chord] = lengths(parser, lambda: parser.expect("with", "a", "chord", "of"))
        return DesignValue(line, "aerofoil", [code, chord], span=parser.span(start))
    if parser.at("a", "loft", "from"):
        parser.i += 3
        root = parser.unary()
        parser.expect("to")
        return DesignValue(line, "loft", [root, parser.unary()], span=parser.span(start))
    if parser.at("the", "print", "check", "of", "the", "file"):
        parser.i += 6
        return DesignValue(line, "check file", [parser.unary()], span=parser.span(start))
    if parser.at("the", "print", "check", "of"):
        parser.i += 4
        return DesignValue(line, "check", [parser.unary()], span=parser.span(start))
    if parser.at("a", "shape", "from") and parser.i + 3 < len(parser.tokens):
        parser.i += 3
        return DesignValue(line, "load", [parser.unary()], span=parser.span(start))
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
    """Words after a value that change it, or None: '2 centimetres' (a length: in millimetres), 'part moved up by
    5', ..."""
    if parser.in_lengths:
        return None
    unit = unit_here(parser)
    if unit is not None:
        return in_millimetres(parser, value, unit)
    return design_change(parser, start, value)  # part moved up by 5, ...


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


def _lengths(line, captured, *slots):
    """Lengths captured by a sentence, made millimetres as 'lengths' does for values: a unit at the end of the last
    covers the ones before it that have none ('move part by 1, 2, 3 centimetres')."""
    from .matcher import read_value
    read = []
    for slot in slots:
        tokens = list(captured[slot])
        unit = None
        if len(tokens) > 1 and tokens[-1].kind is TokenKind.WORD and tokens[-1].value in UNITS:
            unit = UNITS[tokens.pop().value]
        read.append([read_value(tokens, line), unit])
    later = 1.0
    for item in reversed(read):
        if item[1] is None:
            item[1] = later
        else:
            later = item[1]
    return [_scaled(line, value, unit) for value, unit in read]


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
    deep = "into" in words  # (into ... at a depth; through: all the way)
    size, depth = _lengths(line, captured, "value", "value2") if deep else [*_lengths(line, captured, "value"), None]
    if words[4] == "diameter":
        size = BinaryOp(line, "divide", size, NumberLiteral(line, 2, span=size.span), "divided", span=size.span)
    if depth is None:
        depth = NumberLiteral(line, 0.0, span=size.span)
    side = _words(line, captured, SIDES, "side")
    first, second = ("value3", "value4") if deep else ("value2", "value3")
    if first in captured:  # at x, y
        where = [NumberLiteral(line, 1, span=side.span), *_lengths(line, captured, first, second)]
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


def build_moving(line, captured, patterns):
    if "value3" in captured:
        return _changes(line, captured, "move", _lengths(line, captured, "value", "value2", "value3"))
    way = _words(line, captured, {k: k for k in DIRECTIONS}, "way to move")
    [far] = _lengths(line, captured, "value")
    return _changes(line, captured, "move", [_signed(line, far, sign) for sign in DIRECTIONS[way.value]])


def build_rotating(line, captured, patterns):
    return _changes(line, captured, "rotate", [_value(line, captured, "value"), _words(line, captured, AXES, "axis")])


def build_scaling(line, captured, patterns):
    return _changes(line, captured, "scale", [_value(line, captured, "value")])


def build_export(line, captured, patterns):
    from .matcher import read_file_name, read_value
    from .tree import DesignStep
    return DesignStep(line, "save", [read_value(captured["value"], line), read_file_name(captured["file"], line)])


def build_viewing(line, captured, patterns):
    from .matcher import read_value
    from .tree import DesignStep, TextLiteral
    shown = read_value(captured["value"], line)
    return DesignStep(line, "view", [shown, TextLiteral(line, line.text_at(shown.span), span=shown.span)])


BUILDERS = {"export": build_export, "viewing": build_viewing, "hole": build_hole, "carve": build_carve, "join": build_join, "round": build_round,
            "moving": build_moving, "rotating": build_rotating, "scaling": build_scaling}

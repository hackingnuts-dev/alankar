"""Reading the images and vision pillar's values (alankar/bridges/vision/pillar.py).

Before a value:

    a picture from F        the faces in X        the things in X        the text in X        the edges in X

After one (values.py asks vision_after at VISION_WORDS), each a changed copy:

    X resized to W by H                       X scaled to N percent
    X cropped from X1, Y1 to X2, Y2           X rotated N degrees (clockwise, anticlockwise)
    X flipped (left to right)                 X flipped upside down
    X in grey (gray, black and white)         X in sepia
    X blurred (by N)                          X sharpened
    X brightened by N percent                 X darkened by N percent
    X with the faces blurred                  X with boxes around the faces (the things)

'save X to F' is the AI pillar's words (the checker makes it this pillar's when X is a picture)."""

from __future__ import annotations

from .lexer import TokenKind
from .tree import BinaryOp, NumberLiteral, TextLiteral, VisionValue

VISION_WORDS = frozenset({"resized", "scaled", "cropped", "rotated", "flipped", "in", "blurred", "sharpened",
                          "brightened", "darkened", "with"})
TURNS = {"clockwise": 1, "anticlockwise": -1, "counterclockwise": -1, "anti-clockwise": -1}


def vision_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    if parser.at("a", "picture", "from"):
        parser.i += 3
        return VisionValue(line, "load", [parser.file_name()], span=parser.span(start))
    for words, op in ((("the", "faces", "in"), "faces"), (("the", "things", "in"), "things"),
                      (("the", "text", "in"), "text"), (("the", "edges", "in"), "edges")):
        if parser.at(*words):
            parser.i += 3
            return VisionValue(line, op, [parser.power()], span=parser.span(start))
    return None


def _point(parser):
    """x, y: two numbers with a comma between."""
    x = parser.unary()
    if parser.i >= len(parser.tokens) or parser.tokens[parser.i].kind is not TokenKind.COMMA:
        parser.expect(",")
    parser.i += 1
    return x, parser.unary()


def _negated(line, value):
    if isinstance(value, NumberLiteral) and isinstance(value.value, (int, float)):
        return NumberLiteral(line, -value.value, span=value.span)
    return BinaryOp(line, "times", value, NumberLiteral(line, -1, span=value.span), "times", span=value.span)


def vision_after(parser, start: int, value):
    """Words after a value that make a changed copy of a picture, or None (and the parser where it was)."""
    line = parser.line
    if isinstance(value, (TextLiteral, NumberLiteral)):
        return None  # ('a picture from "photo.jpg" in grey': the picture is changed, not its file's name)
    word = parser.word()
    back = parser.i
    made = lambda op, *more: VisionValue(line, op, [value, *more], span=parser.span(start))  # noqa: E731
    if parser.at("resized", "to"):
        parser.i += 2
        width = parser.unary()
        parser.expect("by")
        return made("resize", width, parser.unary())
    if parser.at("scaled", "to"):
        parser.i += 2
        percent = parser.unary()
        parser.expect("percent")
        return made("scale", percent)
    if parser.at("cropped", "from"):
        parser.i += 2
        x1, y1 = _point(parser)
        parser.expect("to")
        x2, y2 = _point(parser)
        return made("crop", x1, y1, x2, y2)
    if word == "rotated":
        parser.i += 1
        if parser.at("by"):
            parser.i += 1
        if parser.i >= len(parser.tokens):
            parser.i = back
            return None
        angle = parser.unary()
        if not (parser.at("degrees") or parser.at("degree")):
            parser.i = back  # (rotated by 90 around the z axis: the design pillar's)
            return None
        parser.i += 1
        if parser.at("around") or parser.at("about"):
            parser.i = back
            return None
        turn = TURNS.get(parser.word() or "", 0)
        if turn:
            parser.i += 1
        return made("rotate", _negated(line, angle) if turn < 0 else angle)
    if word == "flipped":
        parser.i += 1
        if parser.at("upside", "down"):
            parser.i += 2
            return made("flip upside down")
        if parser.at("left", "to", "right"):
            parser.i += 3
        return made("flip")
    if word == "in":
        for words, op in ((("grey",), "grey"), (("gray",), "grey"), (("black", "and", "white"), "grey"),
                          (("sepia",), "sepia")):
            if parser.at("in", *words):
                parser.i += 1 + len(words)
                return made(op)
        return None
    if word == "blurred":
        parser.i += 1
        if parser.at("by"):
            parser.i += 1
            amount = parser.unary()
            if parser.at("pixels") or parser.at("pixel"):
                parser.i += 1
            return made("blur", amount)
        return made("blur", NumberLiteral(line, 2, span=parser.span(back)))
    if word == "sharpened":
        parser.i += 1
        return made("sharpen")
    if word in ("brightened", "darkened") and parser.at(word, "by"):
        parser.i += 2
        percent = parser.unary()
        parser.expect("percent")
        return made("brighten", percent if word == "brightened" else _negated(line, percent))
    if parser.at("with", "the", "faces", "blurred"):
        parser.i += 4
        return made("faces blurred")
    for what in ("faces", "things"):
        if parser.at("with", "boxes", "around", "the", what):
            parser.i += 5
            return made("boxes", TextLiteral(line, what, span=parser.span(back)))
    return None

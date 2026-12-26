"""Reader, the graphics and games pillar: building its sentences (see patterns/core.patterns: 'game',
'closing', 'frame') and reading its values ('the time since the last frame', ...). Each becomes a GameStep, GameValue
or GameEvent naming an operation of alankar/bridges/games/pillar.py.
"""

from __future__ import annotations

from ..errors import AlankarError
from .lexer import SourceLine, Token, TokenKind
from .tree import ColourWords, GameEvent, GameStep, GameValue, NumberLiteral, TextLiteral, YesNoLiteral


def _words(line: SourceLine) -> list[str]:
    return [t.value for t in line.tokens if t.kind is TokenKind.WORD]


def _value(captured, slot: str, line: SourceLine):
    from .values import read_value
    return read_value(captured[slot], line)


def build_game_window(line: SourceLine, captured, patterns) -> GameStep:
    from ..bridges.games.pillar import DEFAULT_SIZE
    title = (_value(captured, "value", line) if "showing" in _words(line)
             else TextLiteral(line, "Alankar", span=line.tokens[-1].span))
    if "value3" in captured:
        size = [_value(captured, "value2", line), _value(captured, "value3", line)]
    elif "value2" in captured:  # create a game window, 800 by 600
        size = [_value(captured, "value", line), _value(captured, "value2", line)]
    else:
        size = [NumberLiteral(line, n, span=line.tokens[-1].span, written=str(n)) for n in DEFAULT_SIZE]
    resizable = line.tokens[2].value == "resizable"  # create a resizable game window ...
    return GameStep(line, "window", [title, *size, YesNoLiteral(line, resizable, span=line.tokens[2].span)])


def build_game(line: SourceLine, captured, patterns) -> GameStep:
    return GameStep(line, "close", [])


def build_full(line: SourceLine, captured, patterns) -> GameStep:
    """'switch to full screen', 'leave full screen'."""
    first = line.tokens[0]
    return GameStep(line, "full screen", [YesNoLiteral(line, first.value == "switch", span=first.span)])


def build_frame(line: SourceLine, captured, patterns) -> GameEvent:
    return GameEvent(line, "frame")


def _number(line: SourceLine, value, token: Token) -> NumberLiteral:
    return NumberLiteral(line, value, span=token.span, written=str(value))


def read_colour(tokens: list[Token], line: SourceLine):
    """A colour where a game wants one: words ('dark green'), or any value that is text ("#FF8800", a name)."""
    from ..bridges.games.pillar import COLOURS, packed
    from .values import read_value
    span = (tokens[0].span[0], tokens[-1].span[1])
    if all(t.kind is TokenKind.WORD for t in tokens):
        name = " ".join(t.value for t in tokens)
        if name in COLOURS:
            return ColourWords(line, name, packed(*COLOURS[name]), span=span)
        if len(tokens) > 1 and name.split()[0] != "the":
            raise AlankarError(f"I don't know the colour '{line.text_at(span)}'.", at=line,
                               why="A colour is written as one of these words: " + ", ".join(
                                   n for n in COLOURS if "gray" not in n) + ".",
                               fix='Use one of them, or give the colour as text: "#FF8800" (red, green and blue, '
                                   'in hexadecimal), or "the colour 255, 136, 0".', span=span)
    return read_value(tokens, line)


def _slots(captured) -> list[list[Token]]:
    """The values captured, in the order they are written ({value}, {value2}, ...)."""
    keys = sorted((k for k in captured if k.startswith("value")), key=lambda k: int(k[5:] or 1))
    return [captured[k] for k in keys]


def _step(op: str, line: SourceLine, captured, defaults=()) -> GameStep:
    """A game sentence whose values are its slots, in order, then `defaults` for the ones not written."""
    from ..bridges.games.pillar import COLOUR, COLOUR_NAME, OPERATIONS
    from .values import read_value
    takes = OPERATIONS[op].takes
    slots = _slots(captured)
    values = [read_colour(tokens, line) if takes[i] in (COLOUR, COLOUR_NAME) else read_value(tokens, line)
              for i, tokens in enumerate(slots)]
    return GameStep(line, op, values + list(defaults)[:len(takes) - len(values)])


def build_fill(line: SourceLine, captured, patterns) -> GameStep:
    return _step("fill", line, captured)


def build_draw(line: SourceLine, captured, patterns) -> GameStep:
    from ..bridges.games.pillar import NATURAL, TEXT_SIZE
    words = _words(line)
    last = line.tokens[-1]
    if len(_slots(captured)) == 1:  # draw player, draw coins (or a video: the checker knows, by its kind)
        return _step("draw sprite", line, captured)
    if words[1] != "text" and words[1:3] not in (["the", "picture"], ["a", "rectangle"], ["a", "circle"],
                                                  ["a", "line"]):  # draw clip at 20, 20 (, 320 by 180)
        return _step("draw video", line, captured, defaults=[_number(line, NATURAL, last)] * 2)
    if words[1:3] == ["the", "picture"]:
        return _step("picture", line, captured, defaults=[_number(line, NATURAL, last)] * 2)
    if words[1] == "text":
        return _step("text", line, captured, defaults=[_number(line, TEXT_SIZE, last)])
    return _step(words[2], line, captured)  # a rectangle, a circle, a line


def build_animate(line: SourceLine, captured, patterns) -> GameStep:
    return _step("animate", line, captured)


def build_hide(line: SourceLine, captured, patterns) -> GameStep:
    return _step("hide", line, captured)


def build_face(line: SourceLine, captured, patterns) -> GameStep:
    last = line.tokens[-1]
    return _step("face", line, captured, defaults=[YesNoLiteral(line, last.value == "left", span=last.span)])


def _named(table: dict, tokens: list[Token], line: SourceLine, what: str) -> NumberLiteral:
    """A key, or a controller's button, by its words: its number."""
    written = " ".join(str(t.value) for t in tokens)
    span = (tokens[0].span[0], tokens[-1].span[1]) if tokens else line.tokens[-1].span
    if written not in table:
        known = ", ".join(n for n in table if not (len(n) == 1 or (n.startswith("f") and n[1:].isdigit())))
        extra = "the letters, the numbers 0 to 9, f1 to f12, " if what == "key" else ""
        raise AlankarError(f"I don't know the {what} '{line.text_at(span)}'.", at=line,
                           why=f"The {what}s a game can use are {extra}{known}.", fix="Use one of them.",
                           span=span)
    return NumberLiteral(line, table[written], span=span, written=written)


def build_pressed(line: SourceLine, captured, patterns) -> GameEvent:
    from ..bridges.games.pillar import BUTTONS, KEYS
    words = _words(line)
    if words[:3] == ["when", "the", "mouse"]:
        return GameEvent(line, "mouse clicked")
    if words[:3] == ["when", "the", "controller"]:
        return GameEvent(line, "button pressed", _named(BUTTONS, captured["value"], line, "button"))
    event = "key released" if words[-1] == "released" else "key pressed"
    return GameEvent(line, event, _named(KEYS, captured["value"], line, "key"))


def build_play(line: SourceLine, captured, patterns) -> GameStep:
    """'play the sound', 'play the music' (raylib's, or FFmpeg's for other formats: the checker decides), 'play the
    video "intro.mp4"' (the whole file; or a video made with 'a video from'), 'play clip'."""
    words = _words(line)[:3]
    if words[1:3] == ["the", "sound"]:
        return _step("sound", line, captured)
    if words[1:3] == ["the", "music"]:
        return _step("music", line, captured)
    return _step("play video", line, captured)


def build_pausing(line: SourceLine, captured, patterns) -> GameStep:
    return _step("pause video", line, captured)


def build_going(line: SourceLine, captured, patterns) -> GameStep:
    """'go forward 5 seconds in clip': the video first, then the seconds, then which way."""
    from ..bridges.media.pillar import BACK, FORWARD, TO
    from .values import read_value
    how = {"forward": FORWARD, "back": BACK, "to": TO}[_words(line)[1]]
    return GameStep(line, "seek video", [read_value(captured["value2"], line), read_value(captured["value"], line),
                                         _number(line, how, line.tokens[1])])


def build_saving(line: SourceLine, captured, patterns) -> GameStep:
    """'save the frame at 2 seconds of clip to "frame.png"', 'save the sound of clip to "sound.wav"'."""
    from .values import read_value
    if _words(line)[2] == "frame":
        return GameStep(line, "save frame", [read_value(captured["value2"], line), read_value(captured["value"], line),
                                             read_value(captured["value3"], line)])
    return _step("save sound", line, captured)


def build_sound(line: SourceLine, captured, patterns) -> GameStep:
    return _step("volume" if "value" in captured else "stop music", line, captured)


def build_move(line: SourceLine, captured, patterns) -> GameStep:
    return _step("move", line, captured)


def build_apply(line: SourceLine, captured, patterns) -> GameStep:
    from ..bridges.games.pillar import GRAVITY
    from .values import read_value
    if "value2" in captured:  # apply gravity of 500 to balloons
        return GameStep(line, "gravity", [read_value(captured["value2"], line), read_value(captured["value"], line)])
    return _step("gravity", line, captured, defaults=[_number(line, GRAVITY, line.tokens[1])])


def build_bounce(line: SourceLine, captured, patterns) -> GameStep:
    return _step("bounce off" if "value2" in captured else "bounce edges", line, captured)


def build_keep(line: SourceLine, captured, patterns) -> GameStep:
    return _step("keep out" if "value2" in captured else "keep on screen", line, captured)


BUILDERS = {
    "game": build_game_window,
    "closing": build_game,
    "full": build_full,
    "frame": build_frame,
    "fill": build_fill,
    "draw": build_draw,
    "animate": build_animate,
    "hide": build_hide,
    "face": build_face,
    "pressed": build_pressed,
    "play": build_play,
    "pausing": build_pausing,
    "going": build_going,
    "saving": build_saving,
    "sound": build_sound,
    "move": build_move,
    "apply": build_apply,
    "bounce": build_bounce,
    "keep": build_keep,
}


# --- values -------------------------------------------------------------------------------------------------

# Fixed values: the words, and the operation.
FIXED = (
    (("the", "time", "since", "the", "last", "frame"), "frame time"),
    (("the", "time", "since", "the", "game", "started"), "game time"),
    (("the", "frames", "per", "second"), "fps"),
    (("the", "screen", "width"), "screen width"),
    (("the", "screen", "height"), "screen height"),
)


def game_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    for words, op in FIXED:
        if parser.at(*words):
            parser.i += len(words)
            return GameValue(parser.line, op, [], span=parser.span(start))
    if (parser.at("the", "colour") or parser.at("the", "color")) and parser.i + 2 < len(parser.tokens):
        return _colour_value(parser, start)
    if parser.at("a", "sprite") and parser.i + 2 < len(parser.tokens):
        return _sprite_value(parser, start)
    if parser.at("a", "video", "from") and parser.i + 3 < len(parser.tokens):
        parser.i += 3
        return GameValue(parser.line, "video", [parser.sum()], span=parser.span(start))
    if parser.at("the"):
        return _input_value(parser, start)
    return None


def _input_value(parser, start: int):
    """'the space key is down' (or 'is up'), 'the mouse x', 'the mouse y', 'the mouse is down', 'the controller's a
    button is down', 'the controller's left stick x'; None if it isn't one of these."""
    from ..bridges.games.pillar import BUTTONS, KEYS, STICKS
    tokens, line = parser.tokens, parser.line
    i = parser.i + 1

    def words_at(at: int, *words) -> bool:
        return all(at + n < len(tokens) and tokens[at + n].kind is TokenKind.WORD and tokens[at + n].value == w
                   for n, w in enumerate(words))
    if words_at(i, "mouse", "is", "over") and i + 3 < len(tokens):
        parser.i = i + 3
        return GameValue(line, "mouse over", [parser.primary()], span=parser.span(start))
    if words_at(i, "mouse"):
        for words, op in ((("mouse", "x"), "mouse x"), (("mouse", "y"), "mouse y"),
                          (("mouse", "is", "down"), "mouse down")):
            if words_at(i, *words):
                parser.i = i + len(words)
                return GameValue(line, op, [], span=parser.span(start))
        return None
    if words_at(i, "controller") and i + 1 < len(tokens) and tokens[i + 1].kind is TokenKind.POSSESSIVE:
        i += 2
        for name, axis in STICKS.items():
            if words_at(i, *name.split()):
                parser.i = i + len(name.split())
                number = NumberLiteral(line, axis, span=parser.span(start), written=name)
                return GameValue(line, "stick", [number], span=parser.span(start))
        for length in (2, 1):  # the left bumper button, the a button
            if words_at(i + length, "button", "is", "down"):
                button = _named(BUTTONS, tokens[i:i + length], line, "button")
                parser.i = i + length + 3
                return GameValue(line, "button down", [button], span=parser.span(start))
        raise AlankarError("I can't read what this asks about the controller.", at=line,
                           fix="Write 'the controller's a button is down' (or b, x, y, start, ...), or 'the "
                               "controller's left stick x' (or y; or the right stick): from -1 to 1.",
                           span=parser.span(start))
    for length in (2, 1):  # the page up key, the space key
        if not words_at(i + length, "key", "is"):
            continue
        state = tokens[i + length + 2] if i + length + 2 < len(tokens) else None
        if state is None or state.kind is not TokenKind.WORD or state.value not in ("down", "up"):
            continue
        key = _named(KEYS, tokens[i:i + length], line, "key")
        parser.i = i + length + 3
        return GameValue(line, "key down" if state.value == "down" else "key up", [key], span=parser.span(start))
    return None


def _expect(parser, start: int, *words: str) -> None:
    if not parser.at(*words):
        raise AlankarError("I can't read this sprite.", at=parser.line,
                           fix="A sprite is written 'a sprite from \"hero.png\" at 100, 200', 'a sprite from "
                               "\"runner.png\" with 6 pictures at 100, 200' (pictures side by side in one file), or "
                               "'a sprite 40 by 40 in gold at 100, 200' (a coloured box).",
                           span=parser.span(start))
    parser.i += len(words)


def _place(parser, start: int) -> list:
    """'at x, y'."""
    _expect(parser, start, "at")
    x = parser.sum()
    if parser.i >= len(parser.tokens) or parser.tokens[parser.i].kind is not TokenKind.COMMA:
        _expect(parser, start, ",")  # (never there: says how a sprite is written)
    parser.i += 1
    return [x, parser.sum()]


def _sprite_value(parser, start: int):
    """'a sprite from "hero.png" at 100, 200', '... with 6 pictures at ...', 'a sprite 40 by 40 in gold at ...'."""
    parser.i += 2
    if parser.at("from"):
        parser.i += 1
        picture = parser.sum()
        count = NumberLiteral(parser.line, 1, span=parser.span(start), written="1")
        if parser.at("with"):
            parser.i += 1
            count = parser.sum()
            _expect(parser, start, "pictures")
        place = _place(parser, start)
        return GameValue(parser.line, "sprite picture", [picture, count, *place], span=parser.span(start))
    width = parser.sum()
    _expect(parser, start, "by")
    height = parser.sum()
    _expect(parser, start, "in")
    colour_start = parser.i
    while parser.i < len(parser.tokens) and not parser.at("at"):
        parser.i += 1
    colour = read_colour(parser.tokens[colour_start:parser.i], parser.line) if parser.i > colour_start else None
    if colour is None:
        _expect(parser, start, "a colour")
    place = _place(parser, start)
    return GameValue(parser.line, "sprite box", [width, height, colour, *place], span=parser.span(start))


def _colour_value(parser, start: int):
    """'the colour sky blue' (text: "sky blue"), or 'the colour 255, 136, 0' (text: "#FF8800")."""
    from ..bridges.games.pillar import COLOURS, packed
    parser.i += 2
    for name in sorted(COLOURS, key=lambda n: -len(n.split())):  # (dark green before green)
        if parser.at(*name.split()):
            parser.i += len(name.split())
            return ColourWords(parser.line, name, packed(*COLOURS[name]), span=parser.span(start))
    parts = [parser.sum()]
    for _ in range(2):
        if parser.i >= len(parser.tokens) or parser.tokens[parser.i].kind is not TokenKind.COMMA:
            raise AlankarError("A colour made from numbers has three: how much red, green and blue, each from 0 to "
                               "255.", at=parser.line, fix="For example 'the colour 255, 136, 0'.",
                               span=parser.span(start))
        parser.i += 1
        parts.append(parser.sum())
    return GameValue(parser.line, "rgb", parts, span=parser.span(start))

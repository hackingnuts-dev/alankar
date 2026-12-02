"""Reader, the graphics and games pillar: building its sentences (see patterns/core.patterns: 'game',
'closing', 'frame') and reading its values ('the time since the last frame', ...). Each becomes a GameStep, GameValue
or GameEvent naming an operation of alankar/bridges/games/pillar.py.
"""

from __future__ import annotations

from ..errors import AlankarError
from .lexer import SourceLine, Token, TokenKind
from .tree import GameEvent, GameStep, GameValue, NumberLiteral, TextLiteral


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
    return GameStep(line, "window", [title, *size])


def build_game(line: SourceLine, captured, patterns) -> GameStep:
    return GameStep(line, "close", [])


def build_frame(line: SourceLine, captured, patterns) -> GameEvent:
    return GameEvent(line, "frame")


BUILDERS = {
    "game": build_game_window,
    "closing": build_game,
    "frame": build_frame,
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
    return None

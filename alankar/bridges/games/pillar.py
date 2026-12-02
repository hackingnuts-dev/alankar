"""The graphics and games pillar's sentences and values, and the bridge function each becomes.

    create a game window showing "Coin Run", 960 by 540
    every frame:
        fill the screen with sky blue
        draw text "Hello" in white at 20, 20
    show the time since the last frame

Every operation is one call into games_bridge.c (alkg_<tool>), through a small runtime helper (alk_game_<tool>,
alankar/runtime/games.py), all driven by OPERATIONS: the checker checks the values each is given, the translator
makes the call, and the runtime declares it, from this one table.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind

# The kinds of value an operation takes, beyond Alankar's own (Kind.WHOLE, Kind.TEXT, ...).
NUMBER = "number"      # any number: given to the bridge as a decimal
COLOUR = "colour"      # a colour: words ('sky blue'), or text ("#87CEEB"); given to the bridge as 0xRRGGBBAA
KEY = "key"            # a key ('space', 'left', 'w'): given to the bridge as raylib's number for it
SPRITES = "sprites"    # a sprite, or a list of them (the bridge is also told which)


@dataclass(frozen=True)
class Operation:
    tool: str            # the bridge's function is alkg_<tool>; the runtime's helper alk_game_<tool>
    takes: tuple         # the kinds of the values written in the program, in order
    gives: object        # the kind of its answer (None: nothing)
    words: str           # how it is written, for messages


OPERATIONS = {
    # the window and the frames
    "window": Operation("window", (Kind.TEXT, NUMBER, NUMBER), None, "create a game window"),
    "close": Operation("close", (), None, "close the game window"),
    "frame time": Operation("frame_time", (), Kind.DECIMAL, "the time since the last frame"),
    "game time": Operation("game_time", (), Kind.DECIMAL, "the time since the game started"),
    "fps": Operation("fps", (), Kind.WHOLE, "the frames per second"),
    "screen width": Operation("screen_width", (), Kind.WHOLE, "the screen width"),
    "screen height": Operation("screen_height", (), Kind.WHOLE, "the screen height"),
}

# Steps the translator adds itself (not written in a program): starting, each frame, and finishing.
#   begin(stop, program's folder, escape closes the window)  next_frame() -> yes while the game goes on
#   finish()
DEFAULT_SIZE = (800, 450)


def game_nodes(sentences):
    """Every game sentence, value and handler in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import GameEvent, GameStep, GameValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (GameStep, GameValue, GameEvent)):
            yield node
    for sentence in sentences:  # (_every_node leaves out the steps of taught sentences)
        if isinstance(sentence, Teach):
            yield from game_nodes(sentence.body)


def first_game_line(sentences):
    """The first line that uses the games pillar, or None."""
    return next((node.line for node in game_nodes(sentences)), None)


def uses_games(sentences) -> bool:
    return first_game_line(sentences) is not None


def makes_a_window(sentences) -> bool:
    from ...reader.tree import GameStep
    return any(isinstance(node, GameStep) and node.op == "window" for node in game_nodes(sentences))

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

from ...kinds import Kind, RecordKind

# The kinds of value an operation takes, beyond Alankar's own (Kind.WHOLE, Kind.TEXT, ...).
NUMBER = "number"      # any number: given to the bridge as a decimal
COLOUR = "colour"      # a colour: words ('sky blue'), or text ("#87CEEB"); given to the bridge as 0xRRGGBBAA
KEY = "key"            # a key ('space', 'left', 'w'): given to the bridge as raylib's number for it
SPRITES = "sprites"    # a sprite, or a list of them (the bridge is also told which)
SHOWN = "shown"        # anything that can be shown: given to the bridge as its text
COLOUR_NAME = "colour name"  # a colour kept as text (in a sprite): words or text, as COLOUR, but not a number

# A sprite: something in a game, a picture (or a coloured box) with a place, a size and a speed. Its fields are
# a record's, in this order, each 8 bytes: games_bridge.c reads and changes them as its struct Sprite.
SPRITE_FIELDS = (
    ("x", Kind.DECIMAL), ("y", Kind.DECIMAL),                  # its top-left corner, in pixels
    ("width", Kind.DECIMAL), ("height", Kind.DECIMAL),
    ("x speed", Kind.DECIMAL), ("y speed", Kind.DECIMAL),      # pixels a second, across and down
    ("picture", Kind.TEXT),                                    # its picture file ("" for a coloured box)
    ("colour", Kind.TEXT),                                     # a coloured box's colour
    ("pictures", Kind.WHOLE),                                  # how many pictures its file has, side by side
    ("frame", Kind.WHOLE),                                     # which of them it shows, from 1
    ("clock", Kind.DECIMAL),                                   # seconds it has shown that one ("animate")
    ("hidden", Kind.YES_NO),                                   # not drawn, and touches nothing
    ("standing", Kind.YES_NO),                                 # on top of something ("keep ... out of")
    ("flipped", Kind.YES_NO),                                  # facing left: its picture drawn mirrored
)
SPRITE = RecordKind("sprite", SPRITE_FIELDS)

# The colours that can be written as words ('in sky blue'), as red, green, blue (raylib's own, and a few more).
# games_bridge.c has the same table, for colours given as text ("sky blue"); a test checks they match.
COLOURS = {
    "white": (255, 255, 255), "black": (0, 0, 0), "red": (230, 41, 55), "maroon": (190, 33, 55),
    "orange": (255, 161, 0), "gold": (255, 203, 0), "yellow": (253, 249, 0), "green": (0, 228, 48),
    "lime": (0, 158, 47), "dark green": (0, 117, 44), "sky blue": (102, 191, 255), "light blue": (173, 216, 230),
    "blue": (0, 121, 241), "dark blue": (0, 82, 172), "navy": (0, 0, 128), "purple": (200, 122, 255),
    "violet": (135, 60, 190), "dark purple": (112, 31, 126), "pink": (255, 109, 194), "magenta": (255, 0, 255),
    "cyan": (0, 255, 255), "beige": (211, 176, 131), "brown": (127, 106, 79), "dark brown": (76, 63, 47),
    "grey": (130, 130, 130), "gray": (130, 130, 130), "light grey": (200, 200, 200),
    "light gray": (200, 200, 200), "dark grey": (80, 80, 80), "dark gray": (80, 80, 80),
}


def packed(red: int, green: int, blue: int, alpha: int = 255) -> int:
    """A colour as the bridge takes it: 0xRRGGBBAA."""
    return (red << 24) | (green << 16) | (blue << 8) | alpha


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
    # drawing (in this frame; later things on top)
    "fill": Operation("fill", (COLOUR,), None, "fill the screen with"),
    "rectangle": Operation("rectangle", (NUMBER, NUMBER, COLOUR, NUMBER, NUMBER), None, "draw a rectangle"),
    "circle": Operation("circle", (NUMBER, COLOUR, NUMBER, NUMBER), None, "draw a circle"),
    "line": Operation("line", (NUMBER, NUMBER, NUMBER, NUMBER, COLOUR), None, "draw a line"),
    "text": Operation("text", (SHOWN, COLOUR, NUMBER, NUMBER, NUMBER), None, "draw text"),
    "picture": Operation("picture", (Kind.TEXT, NUMBER, NUMBER, NUMBER, NUMBER), None, "draw the picture"),
    "colour": Operation("colour", (Kind.TEXT,), Kind.WHOLE, "a colour"),
    "rgb": Operation("rgb", (NUMBER, NUMBER, NUMBER), Kind.TEXT, "the colour"),
    # sprites
    "sprite picture": Operation("sprite_picture", (Kind.TEXT, Kind.WHOLE, NUMBER, NUMBER), SPRITE, "a sprite from"),
    "sprite box": Operation("sprite_box", (NUMBER, NUMBER, COLOUR_NAME, NUMBER, NUMBER), SPRITE, "a sprite"),
    "draw sprite": Operation("draw_sprite", (SPRITES,), None, "draw"),
    "animate": Operation("animate", (SPRITES, NUMBER), None, "animate"),
    "hide": Operation("hide", (SPRITES,), None, "hide"),
    "face": Operation("face", (SPRITES, Kind.YES_NO), None, "face"),
}
TEXT_SIZE = 24          # 'draw text' without ', size ...'
NATURAL = -1            # 'draw the picture' without a size: as big as the picture is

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

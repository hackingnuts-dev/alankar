"""Translator, the graphics and games pillar: each game sentence and value becomes a call to the runtime's helper for
its operation (alankar/runtime/games.py, which calls games_bridge.c), and the steps that run in a game become a
loop after the program's other steps:

    begin (at the very start: the program's own stop, its folder, and whether Escape closes the window)
    ... the program's steps ...
    top:
        if not next frame (the window was closed, or 'close the game window'): go to done
        the steps under 'every frame:'
        go back to top
    done:
        finish (close the window)

So the steps run in the program itself, and see and change its names like any other steps.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind, ListKind
from ..reader.tree import ColourWords, GameEvent, GameStep, GameValue
from . import instructions as ins
from .instructions import Constant

GAME_TARGETS = ("windows", "web", "linux")
MEDIA_TARGETS = ("windows", "linux")  # (video and sound through FFmpeg: not in a browser yet)


class GameTranslation:
    """Mixed into the Translator."""

    game_handlers: list = []
    makes_game = False   # the program uses the games pillar (so it begins and finishes a game)

    def _for_games(self, line) -> None:
        if self.target not in GAME_TARGETS:
            raise AlankarError(f"Games can't be built for {self.target} yet.", at=line,
                               fix="Build it for Windows or Linux, or put the game's steps inside 'if building "
                                   "for windows:'.")

    def game_call(self, op: str, values: list, node):
        """One of the pillar's operations: a call to its helper (see alankar/bridges/games/pillar.py)."""
        from ..bridges.games.pillar import COLOUR, NUMBER, OPERATIONS, SHOWN, SPRITES
        self._for_games(node.line)
        from ..bridges.media.pillar import MEDIA_OPS
        if op in MEDIA_OPS and self.target not in MEDIA_TARGETS:
            raise AlankarError(f"Video and sound through FFmpeg can't be built for {self.target} yet.", at=node.line,
                               fix="Build it for Windows or Linux, or put these steps inside 'if building for "
                                   "windows:'.")
        operation = OPERATIONS[op]
        operands = []
        for value, wanted in zip(values, operation.takes):
            if wanted == COLOUR:
                operands.append(self.colour(value))
                continue
            if wanted == SHOWN:
                operands.append(self.as_text(self.text_or_value(value)))
                continue
            operand = self.value(value)
            if wanted == SPRITES:  # the sprite (changed where it is kept), and whether it is a list of them
                operands += [operand, Constant(Kind.WHOLE, int(isinstance(operand.kind, ListKind)))]
                continue
            if wanted == NUMBER:
                operand = self.as_kind(operand, Kind.DECIMAL)
            operands.append(operand)
        return self.text_tool(f"game_{operation.tool}", operation.gives or Kind.YES_NO, *operands)

    def colour(self, value):
        """A colour as the bridge takes it (0xRRGGBBAA): worked out now when it is written as words, otherwise
        from its text when the program runs."""
        if isinstance(value, ColourWords):
            return Constant(Kind.WHOLE, value.rgba)
        return self.text_tool("game_colour", Kind.WHOLE, self.value(value))

    def game_sentence(self, sentence) -> bool:
        """Translate a game sentence; False if it isn't one."""
        match sentence:
            case GameStep(op="play sound"):
                from .speech import step as speech_step
                speech_step(self, sentence)  # play clip, with a sound
            case GameStep(op=op, values=values):
                self.game_call(op, values, sentence)
            case GameEvent():
                pass  # (its steps run in the loop after the program's others: see game_loop)
            case _:
                return False
        return True

    def game_value(self, expr: GameValue):
        return self.game_call(expr.op, expr.values, expr)

    def when_pressed(self, handler) -> None:
        """if (it was pressed this frame): its steps."""
        from ..bridges.games.pillar import OPERATIONS
        tool = OPERATIONS[handler.event].tool
        given = [] if handler.value is None else [Constant(Kind.WHOLE, handler.value.value)]
        pressed = self.text_tool(f"game_{tool}", Kind.YES_NO, *given)
        steps, after = self.label(), self.label()
        self.out.append(ins.Branch(pressed, steps, after))
        self.out.append(ins.Label(steps))
        self.steps(handler.body)
        self.out.append(ins.Jump(after))
        self.out.append(ins.Label(after))

    def game_begin(self, folder: str, escape_closes: bool, f11_toggles: bool) -> None:
        self.text_tool("game_begin", Kind.YES_NO, Constant(Kind.TEXT, folder), Constant(Kind.YES_NO, escape_closes),
                       Constant(Kind.YES_NO, f11_toggles))

    def game_loop(self) -> None:
        """After the program's other steps: the frames, until the window is closed; then close it."""
        if not self.makes_game:
            return
        if self.game_handlers:
            self._for_games(self.game_handlers[0].line)
            top, done = self.label(), self.label()
            self.out.append(ins.Label(top))
            going = self.text_tool("game_next_frame", Kind.YES_NO)
            steps = self.label()
            self.out.append(ins.Branch(going, steps, done))
            self.out.append(ins.Label(steps))
            for handler in self.game_handlers:  # (what was pressed this frame, first)
                if handler.event != "frame":
                    self.when_pressed(handler)
            for handler in self.game_handlers:
                if handler.event == "frame":
                    self.steps(handler.body)
            self.out.append(ins.Jump(top))
            self.out.append(ins.Label(done))
        self.text_tool("game_finish", Kind.YES_NO)

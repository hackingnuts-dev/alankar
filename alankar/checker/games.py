"""Checker, the graphics and games pillar: each game sentence and value is given values of the kinds its operation
takes (alankar/bridges/games/pillar.py: OPERATIONS), and the steps that run in a game ('every frame:') are written
at the left edge, in a program that makes a game window.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind, ListKind
from ..reader.tree import GameEvent, GameStep, GameValue, While, YesNoLiteral

_NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_WANTS = {"number": "a number", "colour": "a colour", "colour name": "a colour", "key": "a key",
          "sprites": "a sprite, or a list of sprites"}


class GameChecks:
    """Mixed into the Checker."""

    def _find_game_handlers(self, sentences: list, top: bool = True) -> None:
        """Every 'every frame:' (and the like), before the steps are checked: they are written at the left edge."""
        if top:
            self.game_handlers: list[GameEvent] = []
        for sentence in sentences:
            if isinstance(sentence, GameEvent):
                if not top or sentence.line.file:
                    self._found.append(AlankarError(
                        f"'{sentence.line.text.strip()}' is written at the left edge of the program.",
                        at=sentence.line,
                        why="Its steps run after the program's other steps, for as long as the game goes on."
                            if not sentence.line.file else "A file the program uses only teaches sentences and "
                                                           "fixes values.",
                        fix="Move it to the left edge of the program, outside other steps."))
                    continue
                self.game_handlers.append(sentence)
                continue
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                self._find_game_handlers(inner, top=False)
        if not top:
            return
        for handler in self.game_handlers:
            self._find_game_handlers(handler.body, top=False)
        self._full_screen_needs_window(sentences)
        if not self.game_handlers:
            return
        if not any(isinstance(s, GameStep) and s.op == "window" for s in sentences):
            first = self.game_handlers[0]
            self._found.append(AlankarError(
                f"'{first.line.text.strip()}' needs a game window, and this program doesn't make one.",
                at=first.line, why="A game's frames are drawn in its window, and its keys are pressed there.",
                fix="Make one at the left edge before it, for example 'create a game window showing \"My Game\", "
                    "800 by 450'."))
        forever = next((s for s in sentences if isinstance(s, While) and isinstance(s.condition, YesNoLiteral)
                        and s.condition.value), None)
        if forever is not None:
            first = self.game_handlers[0]
            self._found.append(AlankarError(
                f"The steps for '{first.line.text.strip()}' (line {first.line.number}) would never run.",
                at=forever.line,
                why="A game's frames start after the program's other steps, and 'repeat forever:' never finishes.",
                fix="Put these steps under 'every frame:' instead."))

    def _full_screen_needs_window(self, sentences: list) -> None:
        """'switch to full screen' and 'leave full screen' only in a program that makes a game window."""
        from ..bridges.games.pillar import game_nodes, makes_a_window
        if makes_a_window(sentences):
            return
        first = next((node for node in game_nodes(sentences)
                      if isinstance(node, GameStep) and node.op == "full screen"), None)
        if first is not None:
            self._found.append(AlankarError(
                f"'{first.line.text.strip()}' needs a game window, and this program doesn't make one.",
                at=first.line, why="Full screen is the game window covering the whole screen.",
                fix="Make one at the left edge before it, for example 'create a resizable game window showing "
                    "\"My Game\", 800 by 450'."))

    def _game_values(self, op: str, values: list, line) -> None:
        """Refuse a value of the wrong kind, saying what was wanted."""
        from ..bridges.games.pillar import COLOUR, COLOUR_NAME, KEY, NUMBER, OPERATIONS, SHOWN, SPRITE, SPRITES
        from .checker import a
        operation = OPERATIONS[op]
        if getattr(self, "exact", False):
            raise AlankarError(f"'{operation.words}' can't be used with exact decimals.", at=line,
                               why="A game works out where things are many times a second, with ordinary decimals.",
                               fix="Take out 'use exact decimals'.")
        for value, wanted in zip(values, operation.takes):
            given = self.kind_of(value)
            if wanted == SHOWN:
                continue  # (anything can be shown; 'nothing' is refused by kind_of itself)
            if wanted == NUMBER:
                fits = given in _NUMBERS
            elif wanted in (COLOUR, COLOUR_NAME):
                fits = given is Kind.TEXT
            elif wanted == KEY:
                fits = given is Kind.WHOLE
            elif wanted == SPRITES:
                fits = given == SPRITE or (isinstance(given, ListKind) and given.item == SPRITE)
            else:
                fits = given == wanted
            if not fits:
                why = ('A colour is written as words ("in sky blue") or is text ("#FF8800").'
                       if wanted in (COLOUR, COLOUR_NAME) else
                       "A sprite is made with 'a sprite from \"hero.png\" at 100, 200'." if wanted == SPRITES else "")
                raise AlankarError(f"'{operation.words}' needs {_WANTS.get(wanted) or a(wanted)} here, but "
                                   f"'{line.text_at(value.span)}' is {a(given)}.", at=line, why=why,
                                   fix="Give it a value of that kind.", span=value.span)
        if op in ("picture", "sprite picture"):
            self._game_file(values[0], "picture", line, goes_on=True)
        if op in ("sound", "music"):
            self._game_file(values[0], op, line, goes_on=True)
        if op in ("media sound", "media music"):   # (the media pillar still stops at a missing file)
            self._game_file(values[0], op.removeprefix("media "), line)
        if op in ("video", "play video file"):
            self._game_file(values[0], "video", line)

    def _game_records(self) -> dict:
        """The kinds of record a game has without making them: a sprite."""
        from ..bridges.games.pillar import SPRITE
        from ..bridges.media.pillar import VIDEO
        return {"sprite": (SPRITE, 0), "video": (VIDEO, 0)} if getattr(self, "makes_game", False) else {}

    def _game_file(self, value, what: str, line, goes_on: bool = False) -> None:
        """A picture or sound written in the program is looked for next to it before it is built. In a game
        (goes_on), one that isn't there is a warning, not a mistake: the program is built, and when it runs it says
        so once and carries on without it (a picture shows as a magenta and black check). A placeholder can be made
        for it (alankar assets make NAME, or Create placeholders in Studio). Elsewhere (videos, the media pillar's
        sounds) it is still a mistake."""
        from pathlib import Path
        from ..reader.tree import TextLiteral
        folder = getattr(self, "program_folder", "")
        if not folder or not isinstance(value, TextLiteral):
            return
        from ..saved_runs import looked_for
        looked_for(Path(folder) / value.value)   # (a saved run is built again when this file comes, goes or changes)
        if not (Path(folder) / value.value).exists() and not Path(value.value).is_absolute():
            if not goes_on:
                raise AlankarError(f"I can't find the {what} \"{value.value}\" next to the program.", at=line,
                                   why=f"A program's {what}s are files kept with it, in {folder}.",
                                   fix="Put the file there, or check its name.", span=value.span)
            from ..assets import placeholder_note
            warning = AlankarError(
                f"{value.value} isn't in your game's folder; Alankar can make one for you.",
                at=line, why=f"A game's {what}s are files kept with it, in {folder}. Until this one is there, the game "
                f"runs without it" + (" (the picture shows as a magenta and black check)." if what == "picture"
                                      else " (playing nothing for it)."),
                fix=f"{placeholder_note(value.value)} Or put your own file there, or check its name.",
                span=value.span, warning=True)
            warning.missing_file = value.value   # (for 'alankar assets missing' and Studio's Create placeholders)
            if hasattr(self, "missing_files"):
                self.missing_files.setdefault((str(line), value.value), warning)

    def _game_sentence(self, sentence) -> bool:
        """Check a game sentence; False if it isn't one."""
        match sentence:
            case GameStep(op=op, values=values, line=line):
                from .speech import played
                if played(self, sentence):
                    return True  # play clip, with a sound: the speech and language pillar's
                self._media_sentence(sentence)
                self._game_values(sentence.op, sentence.values, line)
                return True
            case GameEvent():
                return True  # (its steps are checked after the program's others: see _check_game_handlers)
        return False

    def _media_sentence(self, sentence: GameStep) -> None:
        """Sentences the media pillar shares with the games pillar, told apart by what they are given: 'draw clip'
        and 'play clip' (a video), 'play the video "intro.mp4"' (a file), and a sound or music in a format raylib
        can't read (through FFmpeg)."""
        from ..bridges.media.pillar import FIT, RAYLIB_SOUNDS, VIDEO
        from ..reader.tree import NumberLiteral, TextLiteral
        if sentence.op == "draw sprite" and self.kind_of(sentence.values[0]) == VIDEO:
            last = sentence.line.tokens[-1].span
            sentence.op = "draw video"
            sentence.values = sentence.values[:1] + [NumberLiteral(sentence.line, n, span=last, written=str(n))
                                                     for n in (0, 0, FIT, FIT)]
        elif sentence.op == "play video" and self.kind_of(sentence.values[0]) is Kind.TEXT:
            sentence.op = "play video file"
        elif sentence.op in ("sound", "music"):
            name = sentence.values[0]
            if isinstance(name, TextLiteral) and not name.value.lower().endswith(RAYLIB_SOUNDS):
                sentence.op = "media " + sentence.op

    def _game_expr(self, expr: GameValue):
        from ..bridges.games.pillar import OPERATIONS
        self._game_values(expr.op, expr.values, expr.line)
        return OPERATIONS[expr.op].gives

    def _check_game_handlers(self) -> None:
        """A game's steps run after the program's others, again and again: each starts from the names certain to
        have a value when those steps are done."""
        seen: dict[str, GameEvent] = {}
        for handler in self.game_handlers:
            key = f"{handler.event} {getattr(handler.value, 'value', None)}"
            if key in seen:
                self._found.append(AlankarError(
                    f"There are already steps for this, on line {seen[key].line.number}.", at=handler.line,
                    fix="Put all its steps under one of them."))
                continue
            seen[key] = handler
            before, start = set(self.given), set(self.something)
            self.check_steps(handler.body)
            self.given, self.something = before, start & self.something

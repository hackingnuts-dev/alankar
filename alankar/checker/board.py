"""Checker, the hardware pillar: what a board does ('dim the light on pin 5 to 40 percent', I2C, SPI, serial,
Wi-Fi, Bluetooth, sleep), its readings ('the voltage on pin 34'), and the steps that run when something happens
on it ('every 2 seconds:', 'when pin 4 goes high:').

Which board a program is for is only known when it is built (alankar build for esp32), so whether a board has
a pin, a DAC, Wi-Fi or Bluetooth is checked then, against its description file (alankar/backend/arduino.py). Here
only what every board shares is checked: the kinds of values, and where the 'happens' sentences are written.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL, Kind.HUGE)
from ..reader.tree import (BoardAction, BoardEvent, BoardPin, ForEach, FreeMemory, ForRange, NumberLiteral, PinReading, Repeat,
                           Stop, While, YesNoLiteral)

LINE = "line"  # in 'when a line comes in over serial:', the line that came in
# What each role of a BoardAction's values must be (whole: a whole number; number: any number; shown: anything
# that can be shown, sent as its text; text: text).
ROLES = {"pin": "whole", "percent": "number", "volts": "number", "seconds": "number", "count": "whole",
         "register": "whole", "address": "whole", "network": "text", "password": "text", "url": "text",
         "name": "text"}
VALUE_ROLE = {"i2c write": "whole", "spi": "whole", "serial": "shown", "bluetooth": "shown", "post": "shown"}
WORDS = {"pin": "a pin", "percent": "how bright, in percent", "volts": "a voltage", "seconds": "how long",
         "count": "how many bytes", "register": "a register", "address": "an I2C address",
         "network": "the Wi-Fi network's name", "password": "a Wi-Fi password", "url": "a web address",
         "name": "the name to advertise as", "value": "the value"}


class BoardChecks:
    """Mixed into the Checker."""

    def _find_board_handlers(self, sentences: list, top: bool = True) -> None:
        """Every 'happens' sentence, before the steps are checked (they are written at the left edge)."""
        if top:
            self.board_handlers: list[BoardEvent] = []
        for sentence in sentences:
            if isinstance(sentence, BoardEvent):
                if not top or sentence.line.file:
                    self._found.append(AlankarError(
                        "Steps for something that happens on a board are written at the left edge of the program.",
                        at=sentence.line,
                        why="They run after the program's other steps, each time it happens, for as long as the "
                            "board runs." if not sentence.line.file
                        else "A file the program uses only teaches sentences and fixes values.",
                        fix="Move it to the left edge of the program, outside other steps."))
                    continue
                self.board_handlers.append(sentence)
                continue
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                self._find_board_handlers(inner, top=False)
        if top:
            for handler in self.board_handlers:
                self._find_board_handlers(handler.body, top=False)
            forever = next((s for s in sentences if isinstance(s, While) and isinstance(s.condition, YesNoLiteral)
                            and s.condition.value and not _stops(s.body)), None)
            if forever is not None and self.board_handlers:
                first = self.board_handlers[0]
                self._found.append(AlankarError(
                    f"The steps for '{first.line.text.strip()}' (line {first.line.number}) would never run.",
                    at=forever.line,
                    why="Steps for something that happens on a board run after the program's other steps, and "
                        "'repeat forever:' never finishes.",
                    fix="Put these steps under a timer instead, for example 'every 500 milliseconds:'."))

    def _board_value(self, expr, role: str, line) -> None:
        wanted = ROLES.get(role, "shown")
        kind = self.kind_of(expr, may_be_nothing=wanted == "shown")
        what = WORDS.get(role, role)
        if wanted == "whole" and kind is not Kind.WHOLE:
            if role == "pin":
                raise AlankarError("A pin is named by a whole number.", at=line,
                                   fix="For example 'pin 13', 'the built-in light' or 'analogue input 1'.",
                                   span=expr.span)
            raise AlankarError(f"'{line.text_at(expr.span)}' is {_a(kind)}, but {what} is a whole number.",
                               at=line, fix="Use a whole number here, such as 0x48 or 2.", span=expr.span)
        if wanted == "number" and kind not in NUMBERS:
            raise AlankarError(f"'{line.text_at(expr.span)}' is {_a(kind)}, but {what} is a number.", at=line,
                               fix="Use a number here.", span=expr.span)
        if wanted == "text" and kind is not Kind.TEXT:
            raise AlankarError(f"'{line.text_at(expr.span)}' is {_a(kind)}, but {what} is text.", at=line,
                               fix='Use text here, in double quotes: "Home".', span=expr.span)
        if role == "percent" and isinstance(expr, NumberLiteral) and not 0 <= expr.value <= 100:
            raise AlankarError(f"A light can't be dimmed to {expr.value} percent.", at=line,
                               why="0 percent is off and 100 percent is fully on.",
                               fix="Use a number from 0 to 100.", span=expr.span)
        if role == "count" and isinstance(expr, NumberLiteral) and not 1 <= expr.value <= 8:
            raise AlankarError(f"Reading {expr.value} bytes at once can't be done.", at=line,
                               why="The bytes read become one whole number, which holds up to 8 bytes.",
                               fix="Read from 1 to 8 bytes.", span=expr.span)
        if role in ("address", "register") and isinstance(expr, NumberLiteral) and not 0 <= expr.value <= (
                0x7F if role == "address" else 0xFF):
            raise AlankarError(f"{expr.value} can't be an I2C {role}.", at=line,
                               why="I2C addresses go from 0 to 0x7F (127), and registers from 0 to 0xFF (255).",
                               fix="Check the number in the device's datasheet.", span=expr.span)
        if role == "pin" and isinstance(expr, NumberLiteral) and not 0 <= expr.value <= 69:
            raise AlankarError(f"No board has a pin {expr.value}.", at=line,
                               fix="Use the number printed next to the pin on the board.", span=expr.span)

    def _board_sentence(self, sentence) -> bool:
        """Check a hardware sentence; False if it isn't one."""
        match sentence:
            case BoardAction(action=action, values=values, line=line):
                for role, value in values.items():
                    self._board_value(value, VALUE_ROLE.get(action, "shown") if role == "value" else role, line)
                if sentence.name is not None:  # i2c read, spi: a whole number comes back
                    self.give(sentence.name, Kind.WHOLE, line, sentence.name_span)
                    self.something.add(sentence.name)
                return True
            case BoardEvent():
                return True  # (its steps are checked after the program's others: see _check_board_handlers)
        return False

    def _board_expr(self, expr) -> Kind | None:
        """The kind of a board value (None if it isn't one)."""
        match expr:
            case BoardPin(how="analogue input", number=number, line=line):
                if self.kind_of(number) is not Kind.WHOLE:
                    raise AlankarError("An analogue input is named by a whole number.", at=line,
                                       fix="For example 'analogue input 1'.", span=number.span)
                if isinstance(number, NumberLiteral) and number.value < 1:
                    raise AlankarError("Analogue inputs are counted from 1.", at=line,
                                       fix="Write 'analogue input 1' for the first.", span=number.span)
                return Kind.WHOLE
            case BoardPin():
                return Kind.WHOLE
            case PinReading(pin=pin, line=line):
                self._board_value(pin, "pin", line)
                return Kind.DECIMAL
            case FreeMemory():
                return Kind.WHOLE
        return None

    def _check_board_handlers(self) -> None:
        """Each 'happens' sentence's steps run after the program's others, as often as it happens and in any order:
        so each starts from the names certain to have a value when those steps are done."""
        pins: dict[tuple, BoardEvent] = {}
        once: dict[str, BoardEvent] = {}
        for handler in self.board_handlers:
            try:
                if handler.event == "every":
                    self._board_value(handler.value, "seconds", handler.line)
                    if isinstance(handler.value, NumberLiteral) and handler.value.value <= 0:
                        raise AlankarError("A timer needs a time longer than 0.", at=handler.line,
                                           fix="For example 'every 500 milliseconds:'.", span=handler.value.span)
                elif handler.event == "pin":
                    self._board_value(handler.value, "pin", handler.line)
                    if isinstance(handler.value, NumberLiteral):
                        key = (handler.value.value, handler.high)
                        if key in pins:
                            raise AlankarError(
                                f"There are already steps for when pin {handler.value.value} goes "
                                f"{'high' if handler.high else 'low'}, on line {pins[key].line.number}.",
                                at=handler.line, fix="Put all its steps under one of them.")
                        pins[key] = handler
                else:
                    if handler.event in once:
                        raise AlankarError(f"There are already steps for this, on line "
                                           f"{once[handler.event].line.number}.", at=handler.line,
                                           fix="Put all its steps under one of them.")
                    once[handler.event] = handler
            except AlankarError as mistake:
                self._found.append(mistake)
                continue
            before, start = set(self.given), set(self.something)
            if handler.event == "serial":
                self.give(LINE, Kind.TEXT, handler.line, handler.line.tokens[1].span)
                self.something.add(LINE)
            self.check_steps(handler.body)
            self.given, self.something = before, start & self.something


def _stops(steps: list) -> bool:
    """Whether a 'stop' (that leaves this loop) is among these steps."""
    for step in steps:
        if isinstance(step, Stop):
            return True
        if isinstance(step, (While, Repeat, ForEach, ForRange)):
            continue  # (a stop in there leaves that loop)
        if _stops(getattr(step, "body", None) or []) or _stops(getattr(step, "otherwise", None) or []):
            return True
    return False


def _a(kind) -> str:
    from .checker import a  # (the Checker's own way of saying a kind: "text", "a whole number")
    return a(kind)

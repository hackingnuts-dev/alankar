"""Translator, the hardware pillar: what a board does becomes text tools the Arduino back end writes as the
board's own code (alankar/backend/arduino.py), and the 'happens' sentences become a loop after the program's
other steps that, each time round, runs the steps for whatever has happened:

    top:
        if timer 0 is due (every 2000 milliseconds): the steps for 'every 2 seconds:'
        if pin 4 went high since last time:          the steps for 'when pin 4 goes high:'
        if a line came in over serial:               line is that line; the steps for it
        let the board look after itself (Wi-Fi, Bluetooth); go back to top

A computer has no pins or radios, so these are mistakes when building for one (except 'turn pin ... on' and
'pin ... is on', which have always done nothing there), unless kept inside 'if building for arduino:'.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind
from ..reader.tree import BoardAction, BoardEvent, BoardPin, FreeMemory, PinReading
from . import instructions as ins
from .instructions import Constant

LINE = "line"
WHAT = {"free memory": "Free memory", "dim": "Dimming a light", "volts": "Setting a pin's voltage", "sleep": "Sleeping deeply",
        "i2c read": "I2C", "i2c write": "I2C", "spi": "SPI", "serial": "Sending over serial",
        "bluetooth": "Bluetooth", "wifi": "Wi-Fi", "post": "Sending to a web address",
        "advertise": "Bluetooth", "voltage": "Reading a pin's voltage", "reading": "Reading a pin",
        "temperature": "Reading a temperature sensor", "every": "A timer", "pin": "Waiting for a pin",
        "phone connects": "Bluetooth", "phone disconnects": "Bluetooth"}


class BoardTranslation:
    """Mixed into the Translator."""

    board_handlers: list = []  # the 'happens' sentences (every 2 seconds:, when pin 4 goes high:), in order

    def _for_a_board(self, what: str, line) -> None:
        if self.target != "arduino":
            raise AlankarError(f"{WHAT.get(what, what)} needs a board, so it can't be built for {self.target}.",
                               at=line, why="A computer has no pins, sensors or buses of its own.",
                               fix="Build it for a board ('alankar build for esp32 program.alk', or uno or pico), "
                                   "or put it inside 'if building for arduino:'.")

    def board_sentence(self, sentence) -> bool:
        """Translate a hardware sentence; False if it isn't one."""
        if isinstance(sentence, BoardEvent):
            return True  # (its steps run in the loop after the program's others: see board_loop)
        if not isinstance(sentence, BoardAction):
            return False
        self._for_a_board(sentence.action, sentence.line)
        v = sentence.values
        number = lambda role: self.value(v[role])
        text = lambda role: self.as_text(self.text_or_value(v[role]))
        no_register = Constant(Kind.WHOLE, -1)
        match sentence.action:
            case "dim":
                self.text_tool("board_dim", Kind.YES_NO, number("pin"), number("percent"))
            case "volts":
                self.text_tool("board_volts", Kind.YES_NO, number("pin"), number("volts"))
            case "sleep":
                self.text_tool("board_sleep", Kind.YES_NO, number("seconds"))
            case "i2c read":
                register = number("register") if "register" in v else no_register
                got = self.text_tool("i2c_read", Kind.WHOLE, number("address"), register, number("count"))
                self.store(sentence.name, got)
            case "i2c write":
                register = number("register") if "register" in v else no_register
                self.text_tool("i2c_write", Kind.YES_NO, number("address"), register, number("value"))
            case "spi":
                got = self.text_tool("spi_transfer", Kind.WHOLE, number("value"))
                if sentence.name is not None:
                    self.store(sentence.name, got)
            case "serial":
                self.text_tool("serial_send", Kind.YES_NO, text("value"))
            case "bluetooth":
                self.text_tool("bluetooth_send", Kind.YES_NO, text("value"))
            case "wifi":
                password = text("password") if "password" in v else Constant(Kind.TEXT, "")
                self.text_tool("wifi_connect", Kind.YES_NO, text("network"), password)
            case "post":
                self.text_tool("web_post", Kind.YES_NO, text("url"), text("value"))
            case "advertise":
                self.text_tool("bluetooth_advertise", Kind.YES_NO, text("name"))
        return True

    def board_value(self, expr):
        """A board value (None if it isn't one): a named pin, or a reading."""
        match expr:
            case BoardPin(how=how, number=number):
                if self.target != "arduino":
                    raise AlankarError(f"'{expr.line.text_at(expr.span)}' is a board's pin, so it can't be built "
                                       f"for {self.target}.", at=expr.line,
                                       fix="Build it for a board, or put it inside 'if building for arduino:'.")
                which = self.value(number) if number is not None else Constant(Kind.WHOLE, 0)
                return self.text_tool("board_pin", Kind.WHOLE, Constant(Kind.TEXT, how), which)
            case PinReading(what=what, pin=pin):
                self._for_a_board(what, expr.line)
                return self.text_tool("pin_" + what, Kind.DECIMAL, self.value(pin))
            case FreeMemory(used=used):
                if self.target == "bare metal":  # Alankar OS's memory manager
                    return self.text_tool("used_memory" if used else "free_memory", Kind.WHOLE)
                if used:
                    raise AlankarError("'the used memory' is Alankar OS's, so it can only be built for bare metal.",
                                       at=expr.line, why="It is how much of the memory Alankar OS's memory manager "
                                       "looks after is in use. Windows and boards look after memory their own way.",
                                       fix="Build it for bare metal ('alankar build for bare metal program.alk'), or "
                                           "put it inside 'if building for bare metal:'.")
                if self.target != "arduino":
                    raise AlankarError(f"'the free memory' needs a board or bare metal, so it can't be built for "
                                       f"{self.target}.", at=expr.line,
                                       why="It is how much memory is left on a board, or in Alankar OS's memory "
                                           "manager. On Windows, a program's memory comes from Windows, which shares "
                                           "it among every program.",
                                       fix="Build it for a board ('alankar build for esp32 program.alk') or for bare "
                                           "metal, or put it inside 'if building for arduino:' or 'if building "
                                           "for bare metal:'.")
                return self.text_tool("free_memory", Kind.WHOLE)
        return None

    def board_loop(self) -> None:
        """After the program's other steps: run the steps for whatever happens on the board, for as long as it
        runs."""
        if not self.board_handlers:
            return
        if self.target in ("windows", "linux") and all(h.event == "every" for h in self.board_handlers):
            return  # (every 2 seconds:, on Windows and Linux: run by the time and scheduling pillar's clock, translator.scheduling)
        self._for_a_board(self.board_handlers[0].event, self.board_handlers[0].line)
        top = self.label()
        self.out.append(ins.Label(top))
        for number, handler in enumerate(self.board_handlers):
            match handler.event:
                case "every":
                    due = self.text_tool("timer_due", Kind.YES_NO, Constant(Kind.WHOLE, number),
                                         self.value(handler.value))
                case "pin":
                    due = self.text_tool("pin_went", Kind.YES_NO, Constant(Kind.WHOLE, number),
                                         self.value(handler.value), Constant(Kind.YES_NO, handler.high))
                case "serial":
                    due = self.text_tool("serial_line_ready", Kind.YES_NO)
                case _:  # phone connects, phone disconnects
                    due = self.text_tool("phone_event", Kind.YES_NO,
                                         Constant(Kind.YES_NO, handler.event == "phone connects"))
            steps, after = self.label(), self.label()
            self.out.append(ins.Branch(due, steps, after))
            self.out.append(ins.Label(steps))
            if handler.event == "serial":
                self.store(LINE, self.text_tool("serial_line", Kind.TEXT))
            self.steps(handler.body)
            self.out.append(ins.Label(after))
        self.text_tool("board_idle", Kind.YES_NO)
        self.out.append(ins.Jump(top))

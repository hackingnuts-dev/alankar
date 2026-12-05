"""'alankar build for arduino': a program for an Arduino board, made with arduino-cli.

    alankar build for arduino blink.alk                          makes blink_arduino/ with the sketch and its .hex
    alankar build for arduino blink.alk --port COM3              and puts it on the board on COM3
    alankar build for arduino blink.alk --board arduino:avr:nano  for another board (default: an Uno)

This is the second back end the internal instructions were designed for: the same instruction list the LLVM
back end reads becomes an Arduino sketch (C++), which arduino-cli compiles with the board's own compiler. The
program's steps run once, in setup(); 'repeat forever:' keeps a board busy, as most board programs do. What it
shows goes to the Serial Monitor (9600 baud).

A board has no keyboard, files, internet or second core, and very little memory, so only part of Alankar can
be built for one so far: numbers, text, yes or no, maths, ifs, loops, taught sentences, 'fail with' and
'try to', waiting, and the pins. Anything else is a mistake that names its line, suggesting
'if building for windows:' to keep it for computers only.

Whole numbers stay 64-bit; decimals are what the board has (on an Uno, 32-bit, about 7 digits).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..boards import Board, board as find_board, boards
from ..errors import AlankarError, BuildError
from .board_code import NEEDS, constants, pieces
from ..kinds import ChoiceKind, Kind
from ..translator import instructions as ins
from ..translator.instructions import Constant, InstructionList, NamedValue, Place, Temporary

DEFAULT_BOARD = "uno"
_C_TYPES = {Kind.WHOLE: "long long", Kind.DECIMAL: "double", Kind.TEXT: "String", Kind.YES_NO: "bool"}

HEADER = r"""// Made by 'alankar build for {board_key}' from {source}, for the {board}. Change the .alk program, not this file.
#include <Arduino.h>
"""

RUNTIME = r"""
static bool alk_failed = false;
static String alk_failure;

static String alk_whole_text(long long n) {
  char digits[21]; int at = 20; digits[at] = 0;
  bool negative = n < 0;
  unsigned long long left = negative ? 0ULL - (unsigned long long)n : (unsigned long long)n;
  do { digits[--at] = '0' + (char)(left % 10); left /= 10; } while (left);
  if (negative) digits[--at] = '-';
  return String(digits + at);
}

static String alk_decimal_text(double x) {
  char written[24];
#if defined(__AVR__)  // (a decimal there is a float: about 7 digits are real, so show no more than 6)
  double size = x < 0 ? -x : x;
  int places = 6;
  for (double whole = 1; size >= whole * 10 && places > 0; whole *= 10) places--;
  dtostrf(x, 1, places, written);
#else
  dtostrf(x, 1, 6, written);
#endif
  String text(written);
  if (text.indexOf('.') >= 0) {
    while (text.endsWith("0")) text.remove(text.length() - 1);
    if (text.endsWith(".")) text.remove(text.length() - 1);
  }
  return text;
}

static String alk_text(long long n) { return alk_whole_text(n); }
static String alk_text(double x) { return alk_decimal_text(x); }
static String alk_text(bool b) { return b ? "yes" : "no"; }
static String alk_text(const String &s) { return s; }

// what the program shows goes over serial (on a Pico, to the USB connection and to pins GP0 and GP1)
static void alk_print(const String &text) {
  Serial.println(text);
#if ALK_ALSO_SERIAL1
  Serial1.println(text);
#endif
}

static void alk_print_on_the_line(const String &text) {
  Serial.print(text);
#if ALK_ALSO_SERIAL1
  Serial1.print(text);
#endif
}

static void alk_print_flush() {
  Serial.flush();
#if ALK_ALSO_SERIAL1
  Serial1.flush();
#endif
}

static void alk_serial_begin() {
  Serial.begin(ALK_SERIAL_SPEED);
#if ALK_ALSO_SERIAL1
  Serial1.begin(ALK_SERIAL_SPEED);
#endif
}

static void alk_stop(const String &message) {
#ifdef ALK_ROBOT
  rob_stop_motors();  // (a robot that stops with a problem stops moving, too)
#endif
  alk_print(message);
  alk_print_flush();
  while (true) delay(1000);  // a board can't end: it waits here
}

static void alk_pin(long long pin, bool on) {
  pinMode((uint8_t)pin, OUTPUT);
  digitalWrite((uint8_t)pin, on ? HIGH : LOW);
}

static bool alk_pin_is_on(long long pin) {
  pinMode((uint8_t)pin, INPUT_PULLUP);
  return digitalRead((uint8_t)pin) == HIGH;
}

static double alk_round_places(double x, long long places) {
  double scale = pow(10.0, (double)places);
  return round(x * scale) / scale;
}

static long long alk_power(long long base, long long times) {
  long long answer = 1;
  while (times-- > 0) answer *= base;
  return answer;
}
"""

# Maths functions a board has (C's own); the others ('the sine of 30 degrees') are worked out by the translator.
_MATHS = {"round": "round", "ceil": "ceil", "floor": "floor", "sqrt": "sqrt", "sin": "sin", "cos": "cos",
          "tan": "tan", "exp": "exp", "log": "log", "log10": "log10", "fabs": "fabs", "abs": "fabs"}

# What each instruction a board can't do yet is for, to say so in the mistake.
_WHAT = {"AskFor": "asking questions (a board has no keyboard)", "StartWork": "doing things at the same time",
         "StartGenerator": "'give each'", "ChannelSend": "channels", "ChannelTake": "channels",
         "MakeList": "lists", "MakeRecord": "records", "MakeTable": "tables", "CallC": "C functions",
         "MachineCode": "machine instructions", "PatternMatch": "patterns", "ToJson": "JSON",
         "TestResult": "tests", "TestSummary": "tests"}
_TOOLS = {"read_file": "files", "write_file": "files", "get_page": "the internet", "ask_ai": "the AI",
          "run_program": "running other programs", "random_whole": "random numbers", "next_key": "the keyboard"}


@dataclass
class ArduinoBuild:
    sketch: Path              # the .ino file made from the program
    firmware: Path | None     # the compiled program for the board (.hex, .bin or .uf2)
    uploaded: bool
    board: Board | None = None
    elf: Path | None = None   # the same, with names (for the simulator's debugger)
    program_bytes: int | None = None  # how much of the board's program memory it uses
    ram_bytes: int | None = None      # and of its RAM, before it runs
    wiring: list = field(default_factory=list)  # (what it is used for, pin), for the simulator's diagram

    @property
    def hex(self) -> Path | None:
        return self.firmware


class _Sketch:
    """Writes the C++ of one function (setup, or a taught sentence) from its instructions."""

    def __init__(self, program: InstructionList, functions: dict, board: Board):
        self.program, self.functions, self.board = program, functions, board
        self.used: set[str] = set()   # the hardware tools it uses (so only their code goes in the program)
        self.handlers = 0             # how many timers and pin changes it waits for
        self.wiring: list[tuple[str, int]] = []  # (what it is used for, pin): for the simulator's diagram
        self.pins: dict[int, int] = {}  # temporaries holding a named pin ('analogue input 1') -> the pin
        self.where = None  # the line the current steps come from (from the DebugLine markers)
        self.names: dict[str, object] = {}
        self.temporaries: dict[int, object] = {}
        self.code: list[str] = []

    def lacks(self, what: str, why: str | None = None, fix: str | None = None) -> AlankarError:
        """A mistake: the board can't do this (from its description file)."""
        where = f"Line {self.where[0]}: '{self.where[1]}'. " if self.where else ""
        return AlankarError(f"{where}{what}", why=why,
                            fix=fix or "Build it for a board that can (alankar build for esp32), or put it inside "
                                       "'if building for arduino:' and leave it out.")

    def pin(self, operand, use: str) -> str:
        """A pin, checked against the board when it is written as a number."""
        b = self.board
        n = None
        if isinstance(operand, Constant) and isinstance(operand.value, int):
            n = operand.value
        elif isinstance(operand, Temporary) and operand.number in self.pins:
            n = self.pins[operand.number]
        if n is not None:
            self.wiring.append((use, n))
            if n not in b.digital:
                raise self.lacks(f"The {b.name} has no pin {n}.", fix="Use the number printed next to the pin on "
                                 "the board, or a name such as 'the built-in light' or 'analogue input 1'.")
            if n in b.reserved and use == "output":
                raise self.lacks(f"Pin {n} of the {b.name} is used by {b.reserved[n]}.",
                                 why="Turning it on or off would garble what the board sends and receives.",
                                 fix="Use another pin.")
            if n in b.input_only and use in ("output", "dim"):
                raise self.lacks(f"Pin {n} of the {b.name} can only be read, not turned on.",
                                 fix="Use another pin for an output.")
            if use == "dim" and b.dimmable is not None and n not in b.dimmable:
                raise self.lacks(f"Pin {n} of the {b.name} can't be dimmed.",
                                 why=f"Only pins {_listed(sorted(b.dimmable))} can (they have PWM).",
                                 fix="Move the light to one of those pins.")
            if use in ("analogue", "temperature") and n not in b.analogue_inputs:
                raise self.lacks(f"Pin {n} of the {b.name} can't be read as a voltage.",
                                 why=f"Its analogue pins are {_listed(b.analogue_inputs)} ('analogue input 1' is "
                                     f"pin {b.analogue_inputs[0]}).",
                                 fix="Use one of those, or 'analogue input 1'.")
            if use == "volts" and n not in b.analogue_outputs:
                raise self.lacks(f"Pin {n} of the {b.name} can't be given a voltage.",
                                 why=f"Only pins {_listed(b.analogue_outputs)} can (they have a DAC).",
                                 fix="Use one of those pins.")
        return self.value(operand)

    def needs(self, feature: str, what: str) -> None:
        b = self.board
        if feature == "wifi" and not b.wifi:
            raise self.lacks(f"The {b.name} has no Wi-Fi.", why=f"{what} needs a board with Wi-Fi, such as an ESP32.")
        if feature == "bluetooth" and not b.bluetooth:
            raise self.lacks(f"The {b.name} has no Bluetooth.",
                             why=f"{what} needs a board with Bluetooth, such as an ESP32.")
        if feature == "volts" and not b.analogue_outputs:
            raise self.lacks(f"The {b.name} can't give a pin a voltage: it has no DAC.",
                             why="Its pins are either on or off; 'dim the light on pin ...' switches one quickly "
                                 "to look dimmer.",
                             fix="Use 'dim the light on pin 5 to 40 percent', or a board with a DAC (an ESP32).")

    def refuse(self, what: str):
        where = f"Line {self.where[0]}: '{self.where[1]}'. " if self.where else ""
        return AlankarError(f"{where}{what[0].upper() + what[1:]} can't be built for a board yet.",
                            why="A board has no keyboard, files or internet, and very little memory.",
                            fix="Put these steps inside 'if building for windows:', so they are left out of the board's "
                                "program.")

    def kind(self, kind) -> str:
        if isinstance(kind, ChoiceKind):
            return "String"
        if kind not in _C_TYPES:
            raise self.refuse(f"a {kind}")
        return _C_TYPES[kind]

    def value(self, operand) -> str:
        match operand:
            case Constant(kind=Kind.TEXT | ChoiceKind(), value=text) | Constant(kind=ChoiceKind(), value=text):
                return "String(" + _c_text(str(text)) + ")"
            case Constant(kind=Kind.WHOLE, value=n):
                return f"{int(n)}LL"
            case Constant(kind=Kind.DECIMAL, value=x):
                if not isinstance(x, (int, float)):
                    raise self.refuse("exact decimals")
                return repr(float(x))
            case Constant(kind=Kind.YES_NO, value=b):
                return "true" if b else "false"
            case Constant(kind=kind):
                raise self.refuse(f"a {kind}")
            case NamedValue(name=name, kind=kind) | Place(name=name, kind=kind):  # (a Place: given by reference)
                self.names.setdefault(name, kind)
                return _c_name(name)
            case Temporary(number=number, kind=kind):
                self.temporaries.setdefault(number, kind)
                return f"t{number}"
        raise self.refuse("this step")

    def set(self, target: Temporary, expression: str) -> None:
        self.code.append(f"  {self.value(target)} = {expression};")

    def step(self, step) -> None:
        v = self.value
        match step:
            case ins.DebugLine(line=line, text=text):
                self.where = (line, text)
            case ins.StoreName(name=name, operand=operand):
                self.names.setdefault(name, operand.kind)
                self.kind(operand.kind)
                self.code.append(f"  {_c_name(name)} = {v(operand)};")
            case ins.ShowValue(operand=operand, new_line=False):
                self.code.append(f"  alk_print_on_the_line(alk_text({v(operand)}));")
            case ins.ShowValue(operand=operand):
                self.code.append(f"  alk_print(alk_text({v(operand)}));")
            case ins.Calculate(target=target, op=op, left=left, right=right, stop_message=stop):
                a, b = v(left), v(right)
                if op == "join":
                    self.set(target, f"alk_text({a}) + alk_text({b})")
                    return
                if op in ("divide", "remainder", "whole_divide") and stop:
                    message = _c_text(stop.replace("%g", "0").replace("%lld", "0"))
                    self.code.append(f"  if ({b} == 0) alk_stop(String({message}));")
                symbol = {"plus": "+", "minus": "-", "times": "*", "divide": "/", "whole_divide": "/",
                          "bit_and": "&", "bit_or": "|", "bit_xor": "^", "shift_left": "<<", "shift_right": ">>"}
                if op in symbol:
                    self.set(target, f"{a} {symbol[op]} {b}")
                elif op == "remainder":
                    self.set(target, f"fmod({a}, {b})" if target.kind is Kind.DECIMAL else f"{a} % {b}")
                elif op == "power":
                    self.set(target, f"pow({a}, {b})" if target.kind is Kind.DECIMAL else f"alk_power({a}, {b})")
                else:
                    raise self.refuse(f"'{op}'")
            case ins.Negate(target=target, operand=operand):
                self.set(target, f"-{v(operand)}")
            case ins.ToDecimal(target=target, operand=operand):
                self.set(target, f"(double){v(operand)}")
            case ins.ToText(target=target, operand=operand):
                self.set(target, f"alk_text({v(operand)})")
            case ins.Not(target=target, operand=operand):
                self.set(target, f"!{v(operand)}")
            case ins.Compare(target=target, op=op, left=left, right=right):
                symbol = {"is": "==", "is not": "!=", "more": ">", "less": "<", "at least": ">=", "at most": "<="}
                if op not in symbol:
                    raise self.refuse(f"'{op}'")
                self.set(target, f"{v(left)} {symbol[op]} {v(right)}")
            case ins.Contains(target=target, container=container, item=item) if container.kind is Kind.TEXT:
                self.set(target, f"{v(container)}.indexOf({v(item)}) >= 0")
            case ins.TextLength(target=target, text=text):
                self.set(target, f"(long long){v(text)}.length()")
            case ins.Label(number=number):
                self.code.append(f" L{number}:;")
            case ins.Jump(label=label):
                self.code.append(f"  goto L{label};")
            case ins.Branch(condition=condition, if_yes=yes, if_no=no):
                self.code.append(f"  if ({v(condition)}) goto L{yes}; else goto L{no};")
            case ins.TextTool(target=target, tool="round_places", operands=(number, places)):
                self.set(target, f"alk_round_places({v(number)}, {v(places)})")
            case ins.MathsFunction(target=target, name=name, operand=operand) if name in _MATHS:
                self.set(target, f"{_MATHS[name]}((double){v(operand)})")
            case ins.WholeOf(target=target, operand=operand):
                self.set(target, f"(long long){v(operand)}")
            case ins.TextTool(target=target, tool="wait", operands=(seconds,)):
                self.code.append(f"  delay((unsigned long)({v(seconds)} * 1000.0));")
            case ins.TextTool(target=target, tool="pin_on" | "pin_off" as tool, operands=(pin,)):
                self.code.append(f"  alk_pin({self.pin(pin, 'output')}, {'true' if tool == 'pin_on' else 'false'});")
            case ins.TextTool(tool=tool) if tool in NEEDS:
                self.hardware(step)
            case ins.TextTool(tool=tool) if tool.startswith("robot_"):
                self.robot(step)
            case ins.TextTool(target=target, tool="pin_is_on" | "pin_is_off" as tool, operands=(pin,)):
                self.set(target, ("" if tool == "pin_is_on" else "!") + f"alk_pin_is_on({self.pin(pin, 'input')})")
            case ins.TextTool(tool=tool):
                raise self.refuse(_TOOLS.get(tool, f"'{tool.replace('_', ' ')}'"))
            case ins.Call(target=target, function=name, arguments=arguments):
                call = f"{self.functions[name]}({', '.join(v(a) for a in arguments)})"
                self.code.append(f"  {v(target)} = {call};" if target is not None else f"  {call};")
            case ins.GiveBack(value=value):
                self.code.append(f"  return {v(value)};")
            case ins.Fail(message=message):
                self.code.append(f"  alk_failed = true; alk_failure = alk_text({v(message)});")
            case ins.IfFailed(label=label):
                self.code.append(f"  if (alk_failed) goto L{label};")
            case ins.ClearFailure():
                self.code.append("  alk_failed = false;")
            case ins.StopIfFailed(where=where):
                self.code.append(f"  if (alk_failed) alk_stop(String({_c_text(where)}) + alk_failure);")
            case ins.LeaveFailed():
                self.code.append("  return {};")
            case ins.Stop(message=message):
                self.code.append(f"  alk_stop(String({_c_text(message.replace('%%', '%'))}));")
            case ins.ExitProgram():
                self.code.append("  alk_stop(String(\"\"));")
            case _:
                name = type(step).__name__
                raise self.refuse(_WHAT.get(name, "this step"))

    def robot(self, step: ins.TextTool) -> None:
        """A robotics sentence: a call into the robot's core (robot_core.c, copied into the board's program)."""
        from ..bridges.robotics.pillar import OPERATIONS
        symbol = step.tool.removeprefix("robot_")
        operation = next(o for o in OPERATIONS.values() if o.symbol == symbol)
        self.used.add("robot")
        given = []
        for operand in step.operands:
            if operand.kind is Kind.TEXT:
                given.append(f"{self.value(operand)}.c_str()")
            elif operand.kind is Kind.WHOLE:
                given.append(f"(int64_t){self.value(operand)}")
            else:
                given.append(f"(double){self.value(operand)}")
        call = f"rob_{symbol}({', '.join(given)})"
        if operation.gives is None:
            self.code.append(f"  {call};")
        elif operation.gives is Kind.YES_NO:
            self.set(step.target, f"{call} != 0")
        else:
            self.set(step.target, call)
        self.code.append("  if (rob_failed) { rob_failed = 0; alk_failed = true; alk_failure = String(rob_message); }")

    def hardware(self, step: ins.TextTool) -> None:
        """A hardware tool: the board's own code for it (see board_code.py)."""
        v, b, tool, ops, target = self.value, self.board, step.tool, step.operands, step.target
        self.used.add(tool)
        line = lambda code: self.code.append(f"  {code};")
        match tool:
            case "board_pin":
                how, number = ops
                if how.value == "built-in light":
                    self.pins[target.number] = b.built_in_light
                    self.set(target, f"{b.built_in_light}LL")
                elif isinstance(number, Constant):
                    pin = b.analogue_input(number.value)
                    if pin is None:
                        raise self.lacks(f"The {b.name} has no analogue input {number.value}.",
                                         why=f"It has {len(b.analogue_inputs)}: pins "
                                             f"{_listed(b.analogue_inputs)}.",
                                         fix=f"Use analogue input 1 to {len(b.analogue_inputs)}.")
                    self.pins[target.number] = pin
                    self.set(target, f"{pin}LL")
                else:
                    self.set(target, f"alk_analogue_input({v(number)})")
            case "pin_reading" | "pin_voltage" | "pin_temperature":
                function = {"pin_reading": "alk_reading", "pin_voltage": "alk_voltage",
                            "pin_temperature": "alk_temperature"}[tool]
                self.set(target, f"{function}({self.pin(ops[0], 'temperature' if tool == 'pin_temperature' else 'analogue')})")
            case "free_memory":
                self.set(target, "alk_free_memory()")
            case "board_dim":
                line(f"alk_dim({self.pin(ops[0], 'dim')}, (double){v(ops[1])})")
            case "board_volts":
                self.needs("volts", "Giving a pin a voltage")
                line(f"alk_volts({self.pin(ops[0], 'volts')}, (double){v(ops[1])})")
            case "board_sleep":
                line(f"alk_sleep((double){v(ops[0])})")
            case "i2c_read":
                self.set(target, f"alk_i2c_read({v(ops[0])}, {v(ops[1])}, {v(ops[2])})")
            case "i2c_write":
                line(f"alk_i2c_write({v(ops[0])}, {v(ops[1])}, {v(ops[2])})")
            case "spi_transfer":
                self.set(target, f"alk_spi({v(ops[0])})")
            case "serial_send":
                line(f"alk_print({v(ops[0])})")
            case "serial_line_ready":
                self.set(target, "alk_serial_line_ready()")
            case "serial_line":
                self.set(target, "alk_serial_got")
            case "timer_due":
                self.handlers = max(self.handlers, ops[0].value + 1)
                self.set(target, f"alk_timer_due({ops[0].value}, (double){v(ops[1])})")
            case "pin_went":
                self.handlers = max(self.handlers, ops[0].value + 1)
                self.set(target, f"alk_pin_went({ops[0].value}, {self.pin(ops[1], 'input')}, {v(ops[2])})")
            case "board_idle":
                line("delay(1)")  # (lets the board look after Wi-Fi and its watchdog)
            case "wifi_connect":
                self.needs("wifi", "Connecting to Wi-Fi")
                line(f"alk_wifi_connect({v(ops[0])}, {v(ops[1])})")
            case "web_post":
                self.needs("wifi", "Sending to a web address")
                line(f"alk_web_post({v(ops[0])}, {v(ops[1])})")
            case "get_page":
                self.needs("wifi", "Getting a web page")
                self.set(target, f"alk_get_page({v(ops[0])})")
            case "bluetooth_advertise":
                self.needs("bluetooth", "Advertising over Bluetooth")
                line(f"alk_advertise({v(ops[0])})")
            case "bluetooth_send":
                self.needs("bluetooth", "Sending over Bluetooth")
                line(f"alk_bluetooth_send({v(ops[0])})")
            case "phone_event":
                self.needs("bluetooth", "Waiting for a phone")
                self.set(target, f"alk_phone_event({v(ops[0])})")

    def declarations(self, skip: set[str]) -> list[str]:
        lines = [f"  {self.kind(k)} {_c_name(n)}{_zero(k)};" for n, k in self.names.items() if n not in skip]
        lines += [f"  {self.kind(k)} t{n}{_zero(k)};" for n, k in sorted(self.temporaries.items())]
        return lines


def _zero(kind) -> str:
    return {Kind.WHOLE: " = 0", Kind.DECIMAL: " = 0", Kind.YES_NO: " = false"}.get(kind, "")


def _c_name(name: str) -> str:
    return "v_" + re.sub(r"[^A-Za-z0-9_]", lambda m: f"_{ord(m.group()):x}_", name)


def _c_text(text: str) -> str:
    out = []
    for byte in text.encode("utf-8"):
        char = chr(byte)
        out.append(char if 32 <= byte < 127 and char not in '"\\?' else f"\\{byte:03o}")
    return '"' + "".join(out) + '"'


def _listed(numbers) -> str:
    numbers = [str(n) for n in numbers]
    return numbers[0] if len(numbers) == 1 else ", ".join(numbers[:-1]) + " and " + numbers[-1]


ROBOT_RUNTIME = """
// a robot: its core (robot_core.c, with robot_esp32.cpp for its motors and sensors; robot_wiring.h has its pins)
#define ALK_ROBOT 1
#include "robot_core.h"
"""


def sketch_text(program: InstructionList, source_name: str, board: Board | str = DEFAULT_BOARD) -> str:
    """The Arduino sketch (C++) for a program translated for the arduino target, for this board."""
    return sketch_parts(program, source_name, board)[0]


def sketch_parts(program: InstructionList, source_name: str, board: Board | str = DEFAULT_BOARD):
    """The sketch, and what each pin it names is used for: [(output|dim|input|analogue|temperature|volts, pin)]."""
    board = _board(board)
    functions = {f.name: f"alk_taught_{i}" for i, f in enumerate(program.functions)}
    bodies, signatures, sketches = [], [], []
    for f in program.functions:
        if f.generator:
            raise AlankarError(f"'{f.name}' uses 'give each', which can't be built for a board yet.",
                               fix="Use 'give back' with a list, or keep it for computers ('if building for "
                                   "windows:').")
        sketch = _Sketch(program, functions, board)
        sketches.append(sketch)
        returns = sketch.kind(f.result_kind) if f.result_kind is not None else "void"
        params = ", ".join(f"{sketch.kind(kind)}{'&' if name in f.places else ''} {_c_name(name)}"
                           for name, kind in f.params)  # (an input it gives a new value: the caller's own)
        for step in f.instructions:
            sketch.step(step)
        signature = f"static {returns} {functions[f.name]}({params})"
        signatures.append(signature + ";")
        ending = [f"  alk_stop(String({_c_text(f.no_answer_message)}));", "  return {};"] if f.result_kind else []
        bodies += [signature + " {", *sketch.declarations({n for n, _ in f.params}), *sketch.code, *ending, "}", ""]
    main = _Sketch(program, functions, board)
    sketches.append(main)
    for step in program.instructions:
        main.step(step)
    used = set().union(*(s.used for s in sketches))
    handlers = max(s.handlers for s in sketches)
    robot = "robot" in used
    out = [HEADER.replace("{source}", source_name).replace("{board}", board.name).replace("{board_key}", board.key),
           constants(board, handlers), ROBOT_RUNTIME if robot else "", RUNTIME, pieces(used)]
    out += signatures + [""] + bodies
    ending = ["  rob_stop_motors();", "  rob_finish();  // (says if a loop that must run every so often was late)"]         if robot else []
    out += ["void setup() {", "  alk_serial_begin();", *main.declarations(set()), *main.code, *ending, "}", "",
            "void loop() {", "  // the program's steps run in setup(); what happens on the board after them, there too",
            "}", ""]
    wiring = list(dict.fromkeys(w for s in sketches for w in s.wiring))
    return "\n".join(out), wiring


def _board(board: Board | str) -> Board:
    """A board by its key (esp32) or arduino-cli name; another arduino-cli board is treated as an Uno."""
    if isinstance(board, Board):
        return board
    found = find_board(board)
    if found is not None:
        return found
    if ":" in board:  # arduino:avr:nano: built with the Uno's description, for that board
        return replace(find_board(DEFAULT_BOARD), fqbn=board, name=board, key=board.split(":")[-1])
    known = ", ".join(sorted(boards()))
    raise BuildError(f"Alankar has no description of a board called '{board}'. It knows {known}. "
                     f"(A description is a small file in alankar/boards: see its README.)")


def arduino_cli() -> str:
    found = shutil.which("arduino-cli") or next(
        (str(p) for p in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Arduino CLI" / "arduino-cli.exe",)
         if p.exists()), None)
    if found is None:
        raise BuildError("Building for a board needs arduino-cli. Install it (winget install ArduinoSA.CLI), then "
                         "the board's tools: arduino-cli core install arduino:avr")
    return found


def build_for_arduino(source: str, path: Path, folder: Path | None = None, board: Board | str = DEFAULT_BOARD,
                      port: str | None = None, compile_it: bool = True) -> ArduinoBuild:
    """Write the board's program (a sketch) into folder (default: NAME_BOARD next to the program), and compile it
    with arduino-cli; port: also put it on the board there."""
    from ..compiler import check_source
    from ..translator import translate
    board = _board(board)
    program = check_source(source, path)
    robot = getattr(program, "robot", None)
    if robot is not None:  # (the robotics pillar: the robot's file must say how what the program uses is wired)
        from ..bridges.robotics import check_wiring
        check_wiring(program, board, path)
    text, wiring = sketch_parts(translate(program, target="arduino"), path.name, board)
    folder = folder or path.with_name(f"{path.stem}_{board.key}")
    folder.mkdir(parents=True, exist_ok=True)
    sketch = folder / (folder.name + ".ino")  # arduino-cli wants the sketch named after its folder
    sketch.write_text(text, encoding="utf-8", newline="\n")
    if robot is not None:  # its core, the board's motors and sensors, and its pins, beside the sketch
        from ..bridges.robotics import place_board_files
        place_board_files(robot, board.key, folder)
    from .board_code import PIECES
    if any(PIECES[piece] in text for piece in board.large.get("when", [])):  # (more room for a big program)
        board = replace(board, fqbn=f"{board.fqbn}:{board.large['option']}",
                                    flash=int(board.large["flash"]))
    if not compile_it:
        return ArduinoBuild(sketch, None, False, board, wiring=wiring)
    cli = arduino_cli()
    output = folder / "build"
    command = [cli, "compile", "--fqbn", board.fqbn, "--output-dir", str(output), str(folder)]
    if port:
        command += ["--upload", "--port", port]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        lowered = said.lower()
        if "platform not installed" in lowered or ("not found" in lowered and "platform" in lowered):
            raise BuildError(f"arduino-cli doesn't have the tools for the {board.name}. Install them with: "
                             f"arduino-cli core install {':'.join(board.fqbn.split(':')[:2])}\n{said}")
        raise BuildError(f"arduino-cli couldn't build the board's program:\n{said}")
    firmware = next(output.glob(f"*.ino.{board.firmware}"), None)
    return ArduinoBuild(sketch, firmware, bool(port), board, next(output.glob("*.ino.elf"), None),
                        *_sizes(done.stdout), wiring=wiring)


def _sizes(said: str) -> tuple[int | None, int | None]:
    """How much of the board's program memory and RAM the program uses, from what arduino-cli says."""
    program = re.search(r"Sketch uses (\d+) bytes", said)
    ram = re.search(r"Global variables use (\d+) bytes", said)
    return (int(program.group(1)) if program else None, int(ram.group(1)) if ram else None)

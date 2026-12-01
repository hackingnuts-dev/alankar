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
from dataclasses import dataclass
from pathlib import Path

from ..errors import AlankarError, BuildError
from ..kinds import ChoiceKind, Kind
from ..translator import instructions as ins
from ..translator.instructions import Constant, InstructionList, NamedValue, Temporary

DEFAULT_BOARD = "arduino:avr:uno"
_C_TYPES = {Kind.WHOLE: "long long", Kind.DECIMAL: "double", Kind.TEXT: "String", Kind.YES_NO: "bool"}

RUNTIME = r"""// Made by 'alankar build for arduino' from {source}. Change the .alk program, not this file.
#include <Arduino.h>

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
  dtostrf(x, 1, 6, written);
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

static void alk_stop(const String &message) {
  Serial.println(message);
  Serial.flush();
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

static long long alk_power(long long base, long long times) {
  long long answer = 1;
  while (times-- > 0) answer *= base;
  return answer;
}
"""

# What each instruction a board can't do yet is for, to say so in the mistake.
_WHAT = {"AskFor": "asking questions (a board has no keyboard)", "StartWork": "doing things at the same time",
         "StartGenerator": "'give each'", "ChannelSend": "channels", "ChannelTake": "channels",
         "MakeList": "lists", "MakeRecord": "records", "MakeTable": "tables", "CallC": "C functions",
         "MachineCode": "machine instructions", "PatternMatch": "patterns", "ToJson": "JSON",
         "TestResult": "tests", "TestSummary": "tests"}
_TOOLS = {"read_file": "files", "write_file": "files", "get_page": "the internet", "ask_ai": "the AI",
          "run_program": "running other programs", "random_whole": "random numbers"}


@dataclass
class ArduinoBuild:
    sketch: Path       # the .ino file made from the program
    hex: Path | None   # the compiled program for the board
    uploaded: bool


class _Sketch:
    """Writes the C++ of one function (setup, or a taught sentence) from its instructions."""

    def __init__(self, program: InstructionList, functions: dict):
        self.program, self.functions = program, functions
        self.where = None  # the line the current steps come from (from the DebugLine markers)
        self.names: dict[str, object] = {}
        self.temporaries: dict[int, object] = {}
        self.code: list[str] = []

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
            case NamedValue(name=name, kind=kind):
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
            case ins.ShowValue(operand=operand):
                self.code.append(f"  Serial.println(alk_text({v(operand)}));")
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
            case ins.TextTool(target=target, tool="wait", operands=(seconds,)):
                self.code.append(f"  delay((unsigned long)({v(seconds)} * 1000.0));")
            case ins.TextTool(target=target, tool="pin_on" | "pin_off" as tool, operands=(pin,)):
                self.code.append(f"  alk_pin({v(pin)}, {'true' if tool == 'pin_on' else 'false'});")
            case ins.TextTool(target=target, tool="pin_is_on" | "pin_is_off" as tool, operands=(pin,)):
                self.set(target, ("" if tool == "pin_is_on" else "!") + f"alk_pin_is_on({v(pin)})")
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


def sketch_text(program: InstructionList, source_name: str) -> str:
    """The Arduino sketch (C++) for a program translated for the arduino target."""
    functions = {f.name: f"alk_taught_{i}" for i, f in enumerate(program.functions)}
    out = [RUNTIME.replace("{source}", source_name)]
    bodies, signatures = [], []
    for f in program.functions:
        if f.generator:
            raise AlankarError(f"'{f.name}' uses 'give each', which can't be built for a board yet.",
                               fix="Use 'give back' with a list, or keep it for computers ('if building for "
                                   "windows:').")
        sketch = _Sketch(program, functions)
        returns = sketch.kind(f.result_kind) if f.result_kind is not None else "void"
        params = ", ".join(f"{sketch.kind(kind)} {_c_name(name)}" for name, kind in f.params)
        for step in f.instructions:
            sketch.step(step)
        signature = f"static {returns} {functions[f.name]}({params})"
        signatures.append(signature + ";")
        ending = [f"  alk_stop(String({_c_text(f.no_answer_message)}));", "  return {};"] if f.result_kind else []
        bodies += [signature + " {", *sketch.declarations({n for n, _ in f.params}), *sketch.code, *ending, "}", ""]
    main = _Sketch(program, functions)
    for step in program.instructions:
        main.step(step)
    out += signatures + [""] + bodies
    out += ["void setup() {", "  Serial.begin(9600);", *main.declarations(set()), *main.code, "}", "",
            "void loop() {", "  // the program's steps run once, in setup()", "}", ""]
    return "\n".join(out)


def arduino_cli() -> str:
    found = shutil.which("arduino-cli") or next(
        (str(p) for p in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Arduino CLI" / "arduino-cli.exe",)
         if p.exists()), None)
    if found is None:
        raise BuildError("Building for a board needs arduino-cli. Install it (winget install ArduinoSA.CLI), then "
                         "the board's tools: arduino-cli core install arduino:avr")
    return found


def build_for_arduino(source: str, path: Path, folder: Path | None = None, board: str = DEFAULT_BOARD,
                      port: str | None = None, compile_it: bool = True) -> ArduinoBuild:
    from ..compiler import check_source
    from ..translator import translate
    program = check_source(source, path)
    text = sketch_text(translate(program, target="arduino"), path.name)
    folder = folder or path.with_name(path.stem + "_arduino")
    folder.mkdir(parents=True, exist_ok=True)
    sketch = folder / (folder.name + ".ino")  # arduino-cli wants the sketch named after its folder
    sketch.write_text(text, encoding="utf-8", newline="\n")
    if not compile_it:
        return ArduinoBuild(sketch, None, False)
    cli = arduino_cli()
    output = folder / "build"
    command = [cli, "compile", "--fqbn", board, "--output-dir", str(output), str(folder)]
    if port:
        command += ["--upload", "--port", port]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        if "platform not installed" in said.lower() or "not found" in said.lower() and "platform" in said.lower():
            raise BuildError(f"arduino-cli doesn't have the tools for {board}. Install them with: "
                             f"arduino-cli core install {':'.join(board.split(':')[:2])}\n{said}")
        raise BuildError(f"arduino-cli couldn't build the board's program:\n{said}")
    hex_file = next(output.glob("*.ino.hex"), None)
    return ArduinoBuild(sketch, hex_file, bool(port))

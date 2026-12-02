"""'alankar build for arduino': the program as an Arduino sketch, compiled by arduino-cli for an Uno."""

import shutil
import subprocess
from pathlib import Path

import pytest

from alankar.backend.arduino import arduino_cli, build_for_arduino
from alankar.errors import AlankarError, BuildError
from alankar.tools import cli

BLINK = """note: Blinks the LED on the board (pin 13), forever.
to blink a pin:
    turn pin pin on
    wait 0.5 seconds
    turn pin pin off
    wait 0.5 seconds

times is 0
repeat forever:
    blink 13
    add 1 to times
    show "Blinked " joined with times joined with " times"
    if pin 2 is on:
        show "button up"
"""


def _have_arduino_cli() -> bool:
    try:
        arduino_cli()
        return True
    except BuildError:
        return False


def _sketch(tmp_path, source):
    program = tmp_path / "blink.alk"
    program.write_text(source, encoding="utf-8")
    return build_for_arduino(source, program, compile_it=False).sketch.read_text(encoding="utf-8")


def test_the_sketch_turns_pins_waits_and_shows_on_the_serial_monitor(tmp_path):
    sketch = _sketch(tmp_path, BLINK)
    assert "static void alk_taught_0(long long v_pin) {\n  alk_pin(v_pin, true);\n  delay((unsigned long)(0.5 * 1000.0));" \
           in sketch
    assert "void setup() {\n  alk_serial_begin();" in sketch and "#define ALK_SERIAL_SPEED 9600" in sketch
    assert "alk_taught_0(13LL);" in sketch and "alk_print(alk_text(t" in sketch
    assert "alk_pin_is_on(2LL)" in sketch


def test_steps_a_board_cant_do_are_mistakes_naming_the_line(tmp_path):
    with pytest.raises(AlankarError) as mistake:
        _sketch(tmp_path, 'show 1\nscores is a list of 1, 2\n')
    assert str(mistake.value).startswith("Line 2: 'scores is a list of 1, 2'. Lists can't be built for a board yet.")
    with pytest.raises(AlankarError, match="Asking questions"):
        _sketch(tmp_path, 'ask for age\n')
    _sketch(tmp_path, 'if building for windows:\n    ask for age\nturn pin 13 on\n')  # left out of the board's build


def test_pins_do_nothing_on_a_computer(tmp_path):
    from alankar.compiler import build
    exe = build("turn pin 13 on\nshow pin 2 is on\nturn pin 13 off\n", tmp_path / "p.exe").exe
    assert subprocess.run([str(exe)], capture_output=True).stdout.decode().split() == ["no"]


@pytest.mark.skipif(not _have_arduino_cli(), reason="arduino-cli (with arduino:avr) is not installed")
def test_arduino_cli_compiles_it_for_an_uno(tmp_path, capsys):
    program = tmp_path / "blink.alk"
    program.write_text(BLINK, encoding="utf-8")
    assert cli.main(["build", "for", "arduino", str(program)]) == 0
    printed = capsys.readouterr().out
    assert "for the Arduino Uno: blink_uno.ino (the sketch) and blink_uno.ino.hex" in printed
    hex_file = tmp_path / "blink_uno" / "build" / "blink_uno.ino.hex"
    assert hex_file.read_text().startswith(":")  # Intel HEX, ready for the board
    assert "build for arduino" in cli.command_names()

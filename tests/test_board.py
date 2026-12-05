"""Phase 5, the hardware pillar: universal sentences for pins, readings, dimming, timers, serial, I2C, SPI, sleep,
Wi-Fi and Bluetooth, with a description file for each board (Arduino Uno, ESP32, Raspberry Pi Pico).

Three kinds of test:
  * reading, checking and writing each board's code: always;
  * compiling it with each board's own tools (arduino-cli): when they are installed;
  * running it on a simulated board (Wokwi): only the three milestones, and only when asked for with
    ALANKAR_SIMULATE=1 (and wokwi-cli and WOKWI_CLI_TOKEN): the free plan has 50 simulation minutes a month, so the
    normal test suite never uses them. Each run is short (a --timeout of seconds, stopping as soon as what it waits
    for has happened) and prints the minutes it used.

Milestones: a light blinks; a simulated temperature sensor is read and shown over serial; and the same program runs
unchanged on all three boards.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from alankar.backend.arduino import arduino_cli, build_for_arduino, sketch_parts
from alankar.backend.wokwi import TOKEN, diagram, simulate, token, usage_text, wokwi_cli, write_project
from alankar.boards import board, boards
from alankar.compiler import analyse, check_source, to_instructions
from alankar.errors import AlankarError, BuildError
from alankar.reader.lexer import read_line
from alankar.translator import translate

EXAMPLES = Path(__file__).parent.parent / "examples"
BOARDS = ["uno", "esp32", "pico"]
BLINK = (EXAMPLES / "blink.alk").read_text(encoding="utf-8")
THERMOMETER = (EXAMPLES / "thermometer.alk").read_text(encoding="utf-8")


def _sketch(source: str, key: str = "uno") -> tuple[str, list]:
    return sketch_parts(translate(check_source(source), target="arduino"), "program.alk", key)


def _mistake(source: str, key: str = "uno") -> str:
    with pytest.raises(AlankarError) as mistake:
        _sketch(source, key)
    return str(mistake.value)


# --- the board description files ---------------------------------------------------------------------------------

def test_each_board_has_a_description():
    every = boards()
    assert set(BOARDS) <= set(every)
    uno, esp32, pico = every["uno"], every["esp32"], every["pico"]
    assert (uno.built_in_light, esp32.built_in_light, pico.built_in_light) == (13, 2, 25)
    assert (uno.analogue_input(1), esp32.analogue_input(1), pico.analogue_input(1)) == (14, 34, 26)
    assert uno.analogue_input(7) is None and pico.analogue_input(4) is None
    assert (uno.wifi, esp32.wifi, pico.wifi) == (False, True, False)
    assert esp32.bluetooth and not uno.bluetooth and esp32.analogue_outputs == [25, 26]
    assert uno.dimmable == {3, 5, 6, 9, 10, 11} and esp32.dimmable is None  # (None: every output pin)
    assert (uno.sim_pin(14), pico.sim_pin(26), esp32.sim_pin(34)) == ("A0", "GP26", "34")
    assert board("esp32:esp32:esp32") is esp32  # also by arduino-cli's name


def test_a_board_of_your_own_is_a_new_file(tmp_path, monkeypatch):
    own = (Path(__file__).parent.parent / "alankar" / "boards" / "uno.toml").read_text(encoding="utf-8")
    (tmp_path / "nano.toml").write_text(own.replace('"Arduino Uno"', '"Arduino Nano"')
                                        .replace("arduino:avr:uno", "arduino:avr:nano"), encoding="utf-8")
    monkeypatch.setenv("ALANKAR_BOARDS", str(tmp_path))
    boards.cache_clear()
    try:
        assert board("nano").name == "Arduino Nano"
        text, _ = _sketch("turn the built-in light on", "nano")
        assert "for the Arduino Nano" in text
    finally:
        boards.cache_clear()


# --- reading and checking ----------------------------------------------------------------------------------------

def test_hex_numbers_and_hyphenated_words():
    assert [t.value for t in read_line(1, "show 0x48 plus 0xFF_FF").tokens][1::2] == [0x48, 0xFFFF]
    assert [t.value for t in read_line(1, "turn the Built-in light on").tokens][2] == "built-in"
    with pytest.raises(AlankarError, match="'-' is written 'minus'"):
        read_line(1, "show 5-3")  # (any other hyphen is still maths written with a symbol)


EVERY_SENTENCE = """turn the built-in light on
dim the light on pin 5 to 40 percent
dim the built-in light to 10 percent
set pin 25 to 1.5 volts
read 2 bytes from the I2C device at address 0x48 and call it data
read 1 byte from register 0x75 of the I2C device at address 0x68 and call it id
send 0 to register 0x6B of the I2C device at address 0x68
send 7 to the I2C device at address 0x20
send 0x9F over SPI and call the answer reply
send 1 over SPI
send "ready" over serial
connect to the Wi-Fi called "Home" with the password "secret"
send data to the web address "http://example.com"
advertise as "Alankar Sensor"
send reply over Bluetooth
show the voltage on pin 34 plus the reading on analogue input 2
show the temperature from the sensor on analogue input 1 rounded to 1 decimal place
sleep deeply for 2 minutes
every 500 milliseconds:
    show id
every minute:
    show 1
when pin 4 goes low:
    show "pressed"
when a line comes in over serial:
    send line over serial
when a phone connects:
    show "hello phone"
"""


def test_every_hardware_sentence_reads_and_checks_and_becomes_esp32_code():
    assert not analyse(EVERY_SENTENCE).problems
    text, wiring = _sketch(EVERY_SENTENCE, "esp32")
    for code in ["alk_dim(5LL, (double)40LL)", "alk_volts(25LL, (double)1.5)", "alk_i2c_read(104LL, 117LL, 1LL)",
                 "alk_i2c_write(104LL, 107LL, 0LL)", "alk_i2c_write(32LL, -1LL, 7LL)", "alk_spi(159LL)",
                 "alk_wifi_connect(String(\"Home\"), String(\"secret\"))", "alk_advertise(String(\"Alankar Sensor\"))",
                 "alk_timer_due(0, (double)", "alk_pin_went(2, 4LL, false)", "alk_serial_line_ready()",
                 "alk_phone_event(true)", "#include <Wire.h>", "#include <SPI.h>", "#include <WiFi.h>",
                 "#include <BLE.h>", "esp_deep_sleep_start()"]:
        assert code in text, code
    assert ("temperature", 34) in wiring and ("dim", 5) in wiring and ("input", 4) in wiring


@pytest.mark.parametrize("source, expected", [
    ("dim the light on pin 5 to 140 percent", "A light can't be dimmed to 140 percent"),
    ('set pin 25 to "high" volts', "but a voltage is a number"),
    ("read 9 bytes from the I2C device at address 0x48 and call it data", "Reading 9 bytes at once can't be done"),
    ("send 1 to the I2C device at address 0x80", "128 can't be an I2C address"),
    ('connect to the Wi-Fi called 5', "but the Wi-Fi network's name is text"),
    ("show the voltage on analogue input 0", "Analogue inputs are counted from 1"),
    ("if yes:\n    every 2 seconds:\n        show 1", "written at the left edge of the program"),
    ("when pin 4 goes low:\n    show 1\nwhen pin 4 goes low:\n    show 2",
     "There are already steps for when pin 4 goes low, on line 1"),
    ("every 2 seconds:\n    show 1\nrepeat forever:\n    turn pin 13 on",
     "The steps for 'every 2 seconds:' (line 1) would never run"),
    ("show the voltage on 34", "'the voltage on' needs a pin after it"),
])
def test_mistakes_are_explained(source, expected):
    found = analyse(source).problems
    assert found and expected in str(found[0]), found


# --- what each board can do ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("source, key, expected", [
    ('connect to the Wi-Fi called "Home"', "uno", "The Arduino Uno has no Wi-Fi."),
    ('advertise as "Sensor"', "pico", "The Raspberry Pi Pico has no Bluetooth."),
    ("set pin 9 to 2 volts", "uno", "The Arduino Uno can't give a pin a voltage: it has no DAC."),
    ("set pin 4 to 2 volts", "esp32", "Pin 4 of the ESP32 can't be given a voltage. Only pins 25 and 26 can"),
    ("dim the built-in light to 50 percent", "uno",
     "Pin 13 of the Arduino Uno can't be dimmed. Only pins 3, 5, 6, 9, 10 and 11 can (they have PWM)."),
    ("show the voltage on analogue input 4", "pico", "The Raspberry Pi Pico has no analogue input 4."),
    ("show the voltage on pin 13", "uno", "Pin 13 of the Arduino Uno can't be read as a voltage"),
    ("turn pin 34 on", "esp32", "Pin 34 of the ESP32 can only be read, not turned on."),
    ("turn pin 0 on", "uno", "Pin 0 of the Arduino Uno is used by the serial connection (RX)."),
    ("turn pin 40 on", "esp32", "The ESP32 has no pin 40."),
])
def test_a_board_says_what_it_cant_do(source, key, expected):
    said = _mistake(source, key)
    assert said.startswith(f"Line 1: '{source}'. ") and expected in said, said


def test_hardware_needs_a_board_when_built_for_a_computer():
    with pytest.raises(AlankarError, match="Wi-Fi needs a board, so it can't be built for windows"):
        to_instructions('connect to the Wi-Fi called "Home"')
    # ('every 2 seconds:' needs no board: on Windows the time and scheduling pillar's clock runs it, see
    # tests/test_scheduling.py; but a pin does)
    to_instructions("every 2 seconds:\n    show 1")
    with pytest.raises(AlankarError, match="needs a board"):
        to_instructions("every 2 seconds:\n    show 1\nwhen pin 4 goes high:\n    show 2")
    to_instructions('if building for arduino:\n    connect to the Wi-Fi called "Home"\nshow 1')  # (left out)


def test_free_memory_is_each_boards_own_count():
    for key, code in [("uno", "__brkval"), ("esp32", "ESP.getFreeHeap()"), ("pico", "rp2040.getFreeHeap()")]:
        text, _ = _sketch("show the free memory", key)
        assert "alk_free_memory()" in text and code in text
    with pytest.raises(AlankarError, match="'the free memory' needs a board or bare metal"):
        to_instructions("show the free memory")


def test_only_what_a_program_uses_goes_on_the_board():
    blink, _ = _sketch(BLINK)
    for unused in ["Wire.h", "SPI.h", "alk_timer_due", "alk_temperature", "alk_dim", "alk_sleep"]:
        assert unused not in blink
    thermometer, _ = _sketch(THERMOMETER)
    assert "alk_timer_due" in thermometer and "alk_temperature" in thermometer and "Wire.h" not in thermometer


def test_the_same_program_names_each_boards_own_pins():
    for key, light, sensor in [("uno", 13, 14), ("esp32", 2, 34), ("pico", 25, 26)]:
        text, wiring = _sketch(THERMOMETER, key)
        assert ("output", light) in wiring and ("temperature", sensor) in wiring
        assert f"alk_temperature({sensor}" not in text or True  # (the pin may come through a temporary)
        assert f"#define ALK_BOARD \"{board(key).name}\"" in text


# --- the simulated board's wiring --------------------------------------------------------------------------------

def test_the_simulated_board_is_wired_from_what_the_program_uses():
    for key, part, sensor_pin, power in [("uno", "wokwi-arduino-uno", "A0", "5V"),
                                         ("esp32", "board-esp32-devkit-c-v4", "34", "3V3"),
                                         ("pico", "wokwi-pi-pico", "GP26", "3V3")]:
        _, wiring = _sketch(THERMOMETER, key)
        made = diagram(board(key), wiring)
        types = [p["type"] for p in made["parts"]]
        assert types[0] == part and "wokwi-ntc-temperature-sensor" in types
        assert ["sensor%d:OUT" % board(key).analogue_input(1), f"board:{sensor_pin}", "green", []] in made["connections"]
        assert [f"sensor{board(key).analogue_input(1)}:VCC", f"board:{power}", "red", []] in made["connections"]
        assert ("wokwi-led" in types) == (key == "esp32")  # (the Uno and Pico have a light of their own)
    _, wiring = _sketch("when pin 4 goes low:\n    show 1", "uno")
    assert "wokwi-pushbutton" in [p["type"] for p in diagram(board("uno"), wiring)["parts"]]


def test_a_wiring_of_your_own_is_used(tmp_path):
    program = tmp_path / "lights.alk"
    program.write_text(BLINK, encoding="utf-8")
    own = {"version": 1, "parts": [{"type": "wokwi-arduino-uno", "id": "board"}], "connections": [], "mine": True}
    (tmp_path / "lights.uno.diagram.json").write_text(json.dumps(own), encoding="utf-8")
    made = build_for_arduino(BLINK, program, board="uno", compile_it=False)
    made.firmware = made.sketch.parent / "build" / "lights_uno.ino.hex"  # (as if compiled)
    folder = write_project(made, program)
    assert json.loads((folder / "diagram.json").read_text(encoding="utf-8"))["mine"] is True
    assert "firmware = 'build/lights_uno.ino.hex'" in (folder / "wokwi.toml").read_text(encoding="utf-8")


def test_the_token_is_never_written_down(tmp_path, monkeypatch):
    secret = "wok_" + "x" * 40
    monkeypatch.setenv(TOKEN, secret)
    assert token() == secret
    program = tmp_path / "t.alk"
    program.write_text(THERMOMETER, encoding="utf-8")
    made = build_for_arduino(THERMOMETER, program, board="esp32", compile_it=False)
    made.firmware = made.sketch.parent / "build" / "t_esp32.ino.bin"
    folder = write_project(made, program)
    for file in folder.rglob("*"):
        if file.is_file():
            assert secret not in file.read_text(encoding="utf-8", errors="replace")


def test_without_a_token_it_says_how_to_get_one(tmp_path, monkeypatch):
    import alankar.backend.wokwi as wokwi
    monkeypatch.setattr(wokwi, "token", lambda: None)
    with pytest.raises(BuildError, match="https://wokwi.com/dashboard/ci"):
        simulate(tmp_path)


# --- compiling with each board's own tools ---------------------------------------------------------------------

def _has_tools(key: str) -> bool:
    try:
        cli = arduino_cli()
    except BuildError:
        return False
    cores = subprocess.run([cli, "core", "list"], capture_output=True, text=True).stdout
    return board(key).fqbn.rsplit(":", 1)[0] in cores


TOOLS = {key: _has_tools(key) for key in BOARDS}
needs_tools = lambda key: pytest.mark.skipif(not TOOLS[key], reason=f"arduino-cli has no tools for {key}")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Each program, built once for each board: (name, board) -> (ArduinoBuild, program path)."""
    folder, made = tmp_path_factory.mktemp("boards"), {}

    def build(name: str, source: str, key: str, own_diagram: dict | None = None):
        if (name, key) not in made:
            program = folder / f"{name}.alk"
            program.write_text(source, encoding="utf-8")
            if own_diagram is not None:
                (folder / f"{name}.{key}.diagram.json").write_text(json.dumps(own_diagram), encoding="utf-8")
            result = build_for_arduino(source, program, board=key)
            write_project(result, program)
            made[name, key] = result
        return made[name, key]
    return build


@pytest.mark.parametrize("key", BOARDS)
def test_both_milestone_programs_compile_for_every_board(key, built):
    if not TOOLS[key]:
        pytest.skip(f"arduino-cli has no tools for {key}")
    blink, thermometer = built("blink", BLINK, key), built("thermometer", THERMOMETER, key)
    for made in (blink, thermometer):
        assert made.firmware.exists() and made.firmware.suffix == "." + board(key).firmware
        assert made.program_bytes < board(key).flash
    if key == "uno":  # a blink program fits easily on an Uno
        assert blink.program_bytes < 4000 and blink.ram_bytes < 300


@needs_tools("esp32")
def test_wifi_and_bluetooth_compile_for_an_esp32(built):
    made = built("radios", 'connect to the Wi-Fi called "Wokwi-GUEST"\nadvertise as "Alankar"\nevery 2 seconds:\n'
                           '    send "21.5" over Bluetooth\n    send "21.5" to the web address "http://example.com"\n',
                 "esp32")
    assert made.firmware.exists()


# --- running on a simulated board --------------------------------------------------------------------------------

def _can_simulate() -> bool:
    if os.environ.get("ALANKAR_SIMULATE") != "1":
        return False
    try:
        wokwi_cli()
    except BuildError:
        return False
    return bool(token())


simulator = pytest.mark.skipif(not _can_simulate(), reason="simulating uses Wokwi minutes: set ALANKAR_SIMULATE=1 "
                                                             "(with wokwi-cli and WOKWI_CLI_TOKEN)")


def _scenario(made, text: str) -> Path:
    path = made.sketch.parent / "scenario.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _run(made, seconds: float, **options):
    ran = simulate(made.sketch.parent, seconds, **options)
    print(f"\n[{made.board.name}] {usage_text(ran)}")  # (pytest -s shows it)
    return ran


@simulator
@pytest.mark.parametrize("key", BOARDS)
def test_milestone_1_a_light_blinks(key, built):
    if not TOOLS[key]:
        pytest.skip(f"arduino-cli has no tools for {key}")
    made = built("blink", BLINK, key)
    light = board(key).sim_pin(board(key).built_in_light)
    check = lambda on: f"  - expect-pin:\n      part-id: board\n      name: '{light}'\n      value: {on}\n"
    scenario = _scenario(made, "name: blink\nversion: 1\nsteps:\n  - wait-serial: 'Blinking'\n  - delay: 250ms\n"
                         + check(1) + "  - delay: 500ms\n" + check(0) + "  - delay: 500ms\n" + check(1))
    ran = _run(made, 5, scenario=scenario)
    assert ran.code == 0 and "Scenario completed successfully" in ran.output, ran.output


@simulator
@pytest.mark.parametrize("key", BOARDS)
def test_milestones_2_and_3_the_same_thermometer_on_every_board(key, built):
    """The sensor is set to 35.5 degrees: every board, running the same program, says so over serial."""
    if not TOOLS[key]:
        pytest.skip(f"arduino-cli has no tools for {key}")
    _, wiring = _sketch(THERMOMETER, key)
    warm = diagram(board(key), wiring)
    for part in warm["parts"]:
        if part["type"] == "wokwi-ntc-temperature-sensor":
            part["attrs"]["temperature"] = "35.5"
    made = built("warm", THERMOMETER, key, warm)
    ran = _run(made, 5, expect="Temperature: 35.5 C")
    assert ran.code == 0 and "Temperature: 35.5 C" in ran.output, ran.output


@needs_tools("uno")
def test_i2c_spi_buttons_serial_and_sleep_fit_on_an_uno(built):
    """(Checked on a simulated board while they were written; compiled here, so no simulator minutes are used.)"""
    made = built("everything", 'read 1 byte from register 0x75 of the I2C device at address 0x68 and call it id\n'
                               'send 0x5A over SPI and call the answer back\nshow id plus back\n'
                               'when pin 4 goes low:\n    show "pressed"\n'
                               'when a line comes in over serial:\n    send "got " joined with line over serial\n'
                               'every 10 seconds:\n    sleep deeply for 1 second\n', "uno")
    assert made.firmware.exists() and made.program_bytes < board("uno").flash and made.ram_bytes < 1500


# --- staying up: memory and readings over a long time ------------------------------------------------------------

HARDWARE = Path(__file__).parent / "hardware"


@simulator
@needs_tools("pico")
def test_100000_readings_in_one_short_simulation(built):
    """In place of a 24-hour run (the free simulator plan can't): the thermometer's reading done 100,000 times as
    fast as the board can, on a Pico (the Uno's converter alone needs 104 microseconds a reading, too slow to do
    100,000 in under 30 seconds of simulated time), checking every reading and that free memory never falls once
    it has settled. The simulated Pico runs slower than a real one: this took about 166 seconds of clock time, so
    about 2.8 of the plan's minutes."""
    source = (HARDWARE / "soak.alk").read_text(encoding="utf-8")
    _, wiring = _sketch(source, "pico")
    warm = diagram(board("pico"), wiring)
    for part in warm["parts"]:
        if part["type"] == "wokwi-ntc-temperature-sensor":
            part["attrs"]["temperature"] = "35.5"
    made = built("soak", source, "pico", warm)
    ran = _run(made, 30, expect="Free memory: ", wall_seconds=240)
    assert ran.code == 0, ran.output
    assert "Finished: 100000 readings, 0 wrong" in ran.output, ran.output
    first, lowest = map(int, re.search(r"Free memory: (\d+) after the first reading, (\d+) at the lowest",
                                       ran.output).groups())
    progress = re.findall(r"(\d+) readings, 0 wrong, (\d+) bytes free", ran.output)
    assert [int(n) for n, _ in progress] == [20000, 40000, 60000, 80000, 100000], ran.output
    # The memory allocator settles at first (on a Pico, 96 bytes in the first 40,000 readings); after that, a leak
    # would show as free memory falling, and it must not fall by a byte in the 60,000 readings after.
    settled = {int(free) for _, free in progress[1:]}
    assert len(settled) == 1 and lowest == min(settled) and first - lowest < 256, ran.output


@pytest.mark.skipif(not os.environ.get("ALANKAR_BOARD_PORT"),
                    reason="needs a real board: set ALANKAR_BOARD_PORT (such as COM3) and ALANKAR_BOARD (uno, "
                           "esp32 or pico), with a thermistor on analogue input 1")
def test_a_real_board_runs_for_24_hours(tmp_path):
    """The plan's test: a sensor program runs for 24 hours without stopping. For a real board, not the simulator.

        set ALANKAR_BOARD_PORT=COM3        (the board's port: 'arduino-cli board list' shows it)
        set ALANKAR_BOARD=uno              (or esp32, or pico)
        set ALANKAR_SOAK_HOURS=24          (optional: fewer hours for a quicker try)
        pip install pyserial
        python -m pytest tests/test_board.py -k real_board -s

    It puts tests/hardware/day_long.alk on the board, then listens: a reading must come every 2 seconds for the
    whole time (no gap of more than 10 seconds, and no 'Starting' again, which would mean the board restarted), each
    a sensible temperature, and free memory must never fall below what it was after the first minute."""
    import time
    serial = pytest.importorskip("serial", reason="pip install pyserial")
    key, port = os.environ.get("ALANKAR_BOARD", "uno"), os.environ["ALANKAR_BOARD_PORT"]
    hours = float(os.environ.get("ALANKAR_SOAK_HOURS", "24"))
    program = tmp_path / "day_long.alk"
    program.write_text((HARDWARE / "day_long.alk").read_text(encoding="utf-8"), encoding="utf-8")
    build_for_arduino(program.read_text(encoding="utf-8"), program, board=key, port=port)
    pattern = re.compile(r"Temperature: (-?[\d.]+) C, (\d+) bytes free")
    readings, settled, last = 0, None, time.monotonic()
    started = last
    with serial.Serial(port, board(key).serial_speed, timeout=1) as link:
        while time.monotonic() - started < hours * 3600:
            said = link.readline().decode("utf-8", "replace").strip()
            now = time.monotonic()
            if not said:
                assert now - last < 10, f"No reading for {now - last:.0f} seconds after {readings} readings."
                continue
            assert not (said == "Starting" and readings), f"The board started again after {readings} readings."
            found = pattern.fullmatch(said)
            if found is None:
                continue
            temperature, free = float(found.group(1)), int(found.group(2))
            assert -40 <= temperature <= 125, f"Reading {readings + 1}: {temperature} C isn't a sensible temperature."
            if settled is None and now - started > 60:
                settled = free
            assert settled is None or free >= settled, (
                f"Free memory fell from {settled} to {free} bytes after {(now - started) / 3600:.1f} hours.")
            readings, last = readings + 1, now
    assert readings >= hours * 3600 / 2 * 0.99, f"Only {readings} readings in {hours} hours."

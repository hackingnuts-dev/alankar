"""Running a board's program in the Wokwi simulator, with no board at all.

    alankar simulate blink.alk --board esp32      builds it, wires up a simulated board and shows what it sends
                                                  over serial (wokwi-cli, in the terminal)
    alankar build for esp32 blink.alk             also leaves wokwi.toml and diagram.json in blink_esp32/: open
                                                  that folder in VS Code and run 'Wokwi: Start Simulator' to watch
                                                  the board (lights, the sensor's slider, the serial monitor)

The board is wired from what the program uses: a light (with its resistor) on each pin it turns on or dims, a
temperature sensor on each pin it reads a temperature from, a knob (potentiometer) on each pin it reads a voltage
from, and a button on each pin it waits for. A wiring of your own replaces it: put NAME.BOARD.diagram.json (or
NAME.diagram.json) next to the program, made in the Wokwi editor.

wokwi-cli needs a token from https://wokwi.com/dashboard/ci in the environment variable WOKWI_CLI_TOKEN. It is only
ever read from the environment (on Windows, from your user environment too, so a terminal opened before you set it
still works) and passed to wokwi-cli; it is never written to a file or shown.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import sys
from dataclasses import dataclass
from pathlib import Path

from ..boards import Board
from ..errors import BuildError
from .arduino import ArduinoBuild

TOKEN = "WOKWI_CLI_TOKEN"
SIGN_UP = ("Simulating needs a Wokwi token: sign up at https://wokwi.com, make a token at "
           "https://wokwi.com/dashboard/ci, and put it in the environment variable WOKWI_CLI_TOKEN "
           "(in PowerShell: [Environment]::SetEnvironmentVariable(\"WOKWI_CLI_TOKEN\", \"your token\", \"User\")).")
COLOURS = ["red", "green", "yellow", "blue", "orange", "white"]


def wokwi_cli() -> str:
    found = shutil.which("wokwi-cli") or next(
        (str(p) for p in (Path.home() / ".wokwi" / "bin" / "wokwi-cli.exe", Path.home() / ".wokwi" / "bin" / "wokwi-cli")
         if p.exists()), None)
    if found is None:
        raise BuildError("Simulating needs wokwi-cli. Install it (in PowerShell: iwr https://wokwi.com/ci/install.ps1 "
                         "-useb | iex), then try again.")
    return found


def token() -> str | None:
    """The Wokwi token, from the environment only (never from a file)."""
    if os.environ.get(TOKEN):
        return os.environ[TOKEN]
    if sys.platform == "win32":  # set for the user after this terminal started: read it from there
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                value, _ = winreg.QueryValueEx(key, TOKEN)
                return str(value) or None
        except OSError:
            return None
    return None


# --- the simulated board's wiring ---------------------------------------------------------------------------------

def diagram(board: Board, wiring: list[tuple[str, int]]) -> dict:
    """A Wokwi diagram: the board, and a part on each pin the program uses (see the module's notes)."""
    sim = board.simulator
    parts = [{"type": sim["part"], "id": "board", "top": 0, "left": 0, "attrs": {}}]
    connections: list[list] = []
    if board.key == "esp32":
        connections += [["board:TX", "$serialMonitor:RX", "", []], ["board:RX", "$serialMonitor:TX", "", []]]
    elif sim.get("serial") == "usb":  # a Pico: what it shows also goes out on GP0 and GP1
        connections += [["board:GP0", "$serialMonitor:RX", "", []], ["board:GP1", "$serialMonitor:TX", "", []]]
    grounds = list(sim.get("ground", ["GND.1"]))
    power = sim.get("power", "5V")
    ground = lambda n: grounds[n % len(grounds)]
    used: dict[int, str] = {}
    for use, pin in wiring:
        kind = {"output": "light", "dim": "light", "volts": "light", "temperature": "sensor", "analogue": "knob",
                "input": "button"}[use]
        if pin in used:
            continue
        used[pin] = kind
        n = len(used)
        x, y = 260 + 110 * ((n - 1) % 4), -80 + 150 * ((n - 1) // 4)
        at = f"board:{board.sim_pin(pin)}"
        if kind == "light":
            if pin == board.built_in_light and sim.get("has_light"):
                continue  # (the board's own light)
            parts += [{"type": "wokwi-led", "id": f"light{pin}", "top": y, "left": x + 30,
                       "attrs": {"color": COLOURS[n % len(COLOURS)], "label": f"pin {pin}"}},
                      {"type": "wokwi-resistor", "id": f"resistor{pin}", "top": y + 70, "left": x,
                       "rotate": 90, "attrs": {"value": "220"}}]
            connections += [[f"resistor{pin}:1", at, "green", []], [f"resistor{pin}:2", f"light{pin}:A", "green", []],
                            [f"light{pin}:C", f"board:{ground(n)}", "black", []]]
        elif kind == "sensor":
            parts.append({"type": "wokwi-ntc-temperature-sensor", "id": f"sensor{pin}", "top": y, "left": x,
                          "attrs": {"temperature": "24"}})
            connections += [[f"sensor{pin}:OUT", at, "green", []], [f"sensor{pin}:VCC", f"board:{power}", "red", []],
                            [f"sensor{pin}:GND", f"board:{ground(n)}", "black", []]]
        elif kind == "knob":
            parts.append({"type": "wokwi-potentiometer", "id": f"knob{pin}", "top": y, "left": x, "attrs": {}})
            connections += [[f"knob{pin}:SIG", at, "green", []], [f"knob{pin}:VCC", f"board:{power}", "red", []],
                            [f"knob{pin}:GND", f"board:{ground(n)}", "black", []]]
        else:
            parts.append({"type": "wokwi-pushbutton", "id": f"button{pin}", "top": y, "left": x,
                          "attrs": {"color": COLOURS[n % len(COLOURS)], "label": f"pin {pin}"}})
            connections += [[f"button{pin}:1.l", at, "green", []], [f"button{pin}:2.l", f"board:{ground(n)}", "black", []]]
    return {"version": 1, "author": "Alankar", "editor": "wokwi", "parts": parts, "connections": connections,
            "dependencies": {}}


def write_project(made: ArduinoBuild, program: Path | None = None) -> Path:
    """Put wokwi.toml and diagram.json in the build's folder, so wokwi-cli and the VS Code extension can run it.
    A diagram of your own next to the program (NAME.BOARD.diagram.json or NAME.diagram.json) is used instead of a
    made one."""
    folder, board = made.sketch.parent, made.board
    if made.firmware is None:
        raise BuildError("There is nothing to simulate yet: the board's program wasn't compiled.")
    own = None
    if program is not None:
        own = next((p for p in (program.with_name(f"{program.stem}.{board.key}.diagram.json"),
                                program.with_name(f"{program.stem}.diagram.json")) if p.exists()), None)
    picture = json.loads(own.read_text(encoding="utf-8")) if own else diagram(board, made.wiring)
    (folder / "diagram.json").write_text(json.dumps(picture, indent=2) + "\n", encoding="utf-8")
    relative = lambda p: p.relative_to(folder).as_posix()  # (forward slashes, as Wokwi wants)
    whole = made.firmware.with_name(made.firmware.name.replace(".ino.", ".ino.merged."))
    firmware = whole if whole.exists() else made.firmware  # (an ESP32's whole flash: its partitions too)
    lines = ["# Made by Alankar: run it with 'alankar simulate', or open this folder in VS Code and run "
             "'Wokwi: Start Simulator'.", "[wokwi]", "version = 1", f"firmware = '{relative(firmware)}'"]
    if made.elf is not None:
        lines.append(f"elf = '{relative(made.elf)}'")
    (folder / "wokwi.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


# --- running it ---------------------------------------------------------------------------------------------------

@dataclass
class Simulation:
    code: int          # wokwi-cli's exit code: 0 finished (or the expected text came), 42 timed out
    output: str        # what the board sent over serial (and what wokwi-cli said)
    seconds: float = 0.0  # how long the simulation ran: what Wokwi counts against the plan's minutes


USAGE = Path.home() / ".alankar" / "wokwi-usage.log"  # (when and how long each run was: no token, nothing else)
MONTH = 30 * 24 * 3600


def used_recently(now: float | None = None) -> float:
    """Simulation seconds used from this computer in the last 30 days (the free plan's period)."""
    now = time.time() if now is None else now
    total = 0.0
    try:
        for line in USAGE.read_text(encoding="utf-8").splitlines():
            when, _, seconds = line.partition(" ")
            if now - float(when) < MONTH:
                total += float(seconds)
    except (OSError, ValueError):
        pass
    return total


def _note_usage(seconds: float) -> None:
    try:
        USAGE.parent.mkdir(parents=True, exist_ok=True)
        with USAGE.open("a", encoding="utf-8") as log:
            log.write(f"{time.time():.0f} {seconds:.1f}\n")
    except OSError:
        pass


def usage_text(ran: Simulation) -> str:
    return (f"This run used {ran.seconds:.0f} seconds ({ran.seconds / 60:.2f} of the plan's minutes); "
            f"about {used_recently() / 60:.1f} minutes in the last 30 days from this computer.")


def simulate(folder: Path, seconds: float = 10, expect: str | None = None, fail: str | None = None,
             scenario: Path | None = None, echo: bool = False, wall_seconds: float | None = None) -> Simulation:
    """Run the simulated board in folder for at most this many simulated seconds (wokwi-cli's --timeout); expect:
    stop as soon as this text comes over serial; scenario: a Wokwi scenario file (pressing buttons, waiting for
    text). A simulated board can run slower than a real one (a busy Pico, about 6 times slower), and the plan's
    minutes are counted by the clock, so it is also stopped after wall_seconds of clock time (default: twice the
    simulated seconds, and at least 30)."""
    key = token()
    if not key:
        raise BuildError(SIGN_UP)
    command = [wokwi_cli(), str(folder), "--timeout", str(int(seconds * 1000))]
    if expect is not None:
        command += ["--expect-text", expect]
    if fail is not None:
        command += ["--fail-text", fail]
    if scenario is not None:
        command += ["--scenario", str(scenario)]
    env = dict(os.environ, **{TOKEN: key})  # (to wokwi-cli only)
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace")
    said, started = [], None
    limit = wall_seconds if wall_seconds is not None else max(30.0, 2 * seconds)
    stopped = threading.Event()

    def stop() -> None:
        stopped.set()
        process.kill()
    stopper = threading.Timer(limit, stop)  # (counted from the start: connecting is quick)
    stopper.start()
    for line in process.stdout:
        if started is None and line.startswith("Starting simulation"):
            started = time.monotonic()  # (connecting and uploading aren't counted)
        if echo:  # show what the board says as it says it
            print(line, end="", flush=True)
        said.append(line)
    code = process.wait()
    stopper.cancel()
    if stopped.is_set():
        said.append(f"Stopped after {limit:g} seconds of clock time (the simulated board was running slowly).\n")
    used = time.monotonic() - started if started is not None else 0.0
    if used:
        _note_usage(used)
    return Simulation(code, "".join(said), used)

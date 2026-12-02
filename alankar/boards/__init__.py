"""Board description files: what each board has (pins, buses, radios, memory), one small file per board.

The universal hardware sentences ("turn the built-in light on", "the temperature from the sensor on analogue
input 1", "dim the light on pin 5 to 40 percent") mean the same on every board; the board file says which pin
each named one is, and the Arduino back end uses it to write the board's own code, or to say clearly what a board
can't do: "The Arduino Uno has no Wi-Fi."

A new board is a new .toml file here (or in a folder named by ALANKAR_BOARDS), not a new compiler.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

HERE = Path(__file__).parent


def _numbers(written) -> set[int] | None:
    """'0-5, 12-19' -> {0, ..., 5, 12, ..., 19}; a list stays a list; 'all outputs' -> None (every pin)."""
    if isinstance(written, list):
        return set(written)
    if written == "all outputs":
        return None
    found: set[int] = set()
    for part in str(written).split(","):
        low, _, high = part.strip().partition("-")
        found.update(range(int(low), int(high or low) + 1))
    return found


@dataclass
class Board:
    key: str                     # uno, esp32, pico: what 'alankar build for ...' and '--board' call it
    name: str                    # Arduino Uno
    fqbn: str                    # arduino:avr:uno
    firmware: str                # hex, bin, uf2
    digital: set[int]
    built_in_light: int
    analogue_inputs: list[int]
    dimmable: set[int] | None    # None: every output pin
    analogue_outputs: list[int]
    input_only: set[int]
    reserved: dict[int, str]
    volts: float
    analogue_bits: int
    deep_sleep: str              # deep sleep, power down, light
    i2c: dict
    spi: dict
    serial_speed: int
    wifi: bool
    bluetooth: bool
    ram: int
    flash: int
    simulator: dict = field(default_factory=dict)
    large: dict = field(default_factory=dict)  # when: pieces that need more room; option: arduino-cli's; flash
    index_url: str = ""          # where arduino-cli finds the board's tools, when they don't come from Arduino

    @property
    def core(self) -> str:
        """arduino-cli's name for the board's tools: esp32:esp32:esp32 -> esp32:esp32."""
        return ":".join(self.fqbn.split(":")[:2])

    def sim_pin(self, pin: int) -> str:
        """The simulator's name for a pin of this board (A0 on an Uno, GP26 on a Pico)."""
        names = {int(k): v for k, v in self.simulator.get("pin_names", {}).items()}
        return names.get(pin, self.simulator.get("pin_prefix", "") + str(pin))

    def analogue_input(self, number: int) -> int | None:
        """analogue input 1 -> the pin (A0 on an Uno)."""
        return self.analogue_inputs[number - 1] if 1 <= number <= len(self.analogue_inputs) else None


def _read(path: Path) -> Board:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    pins, power, buses, radios = data["pins"], data["power"], data["buses"], data["radios"]
    return Board(
        key=path.stem, name=data["name"], fqbn=data["fqbn"], firmware=data["firmware"],
        digital=_numbers(pins["digital"]), built_in_light=pins["built_in_light"],
        analogue_inputs=list(pins["analogue_inputs"]), dimmable=_numbers(pins["dimmable"]),
        analogue_outputs=list(pins["analogue_outputs"]), input_only=set(pins.get("input_only", [])),
        reserved={int(k): v for k, v in pins.get("reserved", {}).items()},
        volts=float(power["volts"]), analogue_bits=int(power["analogue_bits"]), deep_sleep=power["deep_sleep"],
        i2c=dict(buses["i2c"]), spi=dict(buses["spi"]), serial_speed=int(buses["serial_speed"]),
        wifi=bool(radios["wifi"]), bluetooth=bool(radios["bluetooth"]),
        ram=int(data["memory"]["ram"]), flash=int(data["memory"]["flash"]), simulator=dict(data.get("simulator", {})),
        large=dict(data.get("large", {})), index_url=data.get("index_url", ""))


def _folders() -> list[Path]:
    extra = [Path(p) for p in os.environ.get("ALANKAR_BOARDS", "").split(os.pathsep) if p]
    return [*extra, HERE]


@cache
def boards() -> dict[str, Board]:
    """Every board there is a description file for, by its key."""
    found: dict[str, Board] = {}
    for folder in reversed(_folders()):  # (a file of your own replaces the built-in one of the same name)
        for path in sorted(folder.glob("*.toml")):
            found[path.stem] = _read(path)
    return found


def board(key_or_fqbn: str) -> Board | None:
    """A board by its key (esp32) or arduino-cli's name for it (esp32:esp32:esp32)."""
    every = boards()
    return every.get(key_or_fqbn.lower()) or next((b for b in every.values() if b.fqbn == key_or_fqbn), None)

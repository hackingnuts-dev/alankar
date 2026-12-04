"""Robot and world description files: what a robot is (its wheels, sensors, arm; how a real one is wired to a board),
and what a simulated world has in it (walls, lines on the floor, balls), one small file each.

    use the robot "rover"                 alankar/robots/rover.toml (or rover.toml next to the program)
    simulate the world "oval track"       alankar/robots/worlds/oval_track.toml (or a file next to the program)

The same program drives the robot in the simulator and on a board: the robot's file gives the simulator its sizes
and the board its pins. A new robot is a new .toml file, here, next to the program, or in a folder named by
ALANKAR_ROBOTS (as boards are: alankar/boards).
"""

from __future__ import annotations

import math
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).parent
KINDS = {"wheeled": 1, "arm": 2, "balancing": 3}
SECTIONS = ("wheels", "body", "distance_sensor", "line_sensors", "camera", "arm", "balance", "simulator")
BOARDS = ("esp32",)  # the boards a robot's file can say how it is wired to


class RobotFileError(Exception):
    pass


def _folders(program_folder: Path | None, *below: str) -> list[Path]:
    extra = [Path(p) for p in os.environ.get("ALANKAR_ROBOTS", "").split(os.pathsep) if p]
    near = [program_folder] if program_folder else []
    return [*near, *extra, HERE.joinpath(*below)]


def _file_name(name: str) -> str:
    """'oval track' -> oval_track.toml; 'kitchen.toml' stays."""
    name = name.strip()
    return name if name.lower().endswith(".toml") else name.lower().replace(" ", "_").replace("-", "_") + ".toml"


def _find(name: str, folders: list[Path]) -> Path | None:
    for folder in folders:
        found = folder / _file_name(name)
        if found.is_file():
            return found
    return None


def _built_in(*below: str) -> list[str]:
    return sorted(p.stem.replace("_", " ") for p in HERE.joinpath(*below).glob("*.toml"))


@dataclass
class Robot:
    key: str
    name: str
    kind: str
    data: dict
    path: Path

    def has(self, part: str) -> bool:
        """wheels, distance sensor, line sensors, camera, arm, balance."""
        return part.replace(" ", "_") in self.data

    def description(self) -> str:
        """What the core and the simulator are told: key=value;... (numbers only)."""
        written = "".join(c for c in self.name if c not in ";=")
        parts = [f"kind={KINDS[self.kind]}", f"name={written}"]
        for section in SECTIONS:
            for key, value in self.data.get(section, {}).items():
                if isinstance(value, bool):
                    value = int(value)
                if isinstance(value, (int, float)):
                    parts.append(f"{section}_{key}={value:g}" if isinstance(value, float) else f"{section}_{key}={value}")
        return ";".join(parts)

    def wiring(self, board_key: str) -> dict | None:
        return self.data.get(board_key)


def find_robot(name: str, program_folder: Path | None = None) -> Robot:
    path = _find(name, _folders(program_folder))
    if path is None:
        raise RobotFileError(f"There is no robot called \"{name}\". The robots Alankar knows are "
                             f"{_listed(_built_in())}; a robot of your own is a file such as {_file_name(name)} next "
                             "to the program (copy alankar/robots/rover.toml and change it).")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as problem:
        raise RobotFileError(f"The robot's file {path.name} can't be read: {problem}") from None
    kind = data.get("kind", "wheeled")
    if kind not in KINDS:
        raise RobotFileError(f"The robot's file {path.name} says its kind is \"{kind}\", but a robot is "
                             f"{_listed(sorted(KINDS), 'or')}.")
    return Robot(path.stem, str(data.get("name", path.stem)), kind, data, path)


def _listed(items, joining: str = "and") -> str:
    items = [f'"{i}"' for i in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {joining} " + items[-1]


# --- worlds -------------------------------------------------------------------------------------------------------

def _colour(written) -> tuple[int, int, int]:
    from ..bridges.games.pillar import COLOURS
    if isinstance(written, list) and len(written) == 3:
        return tuple(int(c) for c in written)
    if isinstance(written, str):
        if written.startswith("#") and len(written) == 7:
            return tuple(int(written[i:i + 2], 16) for i in (1, 3, 5))
        if written.lower() in COLOURS:
            return COLOURS[written.lower()]
    raise RobotFileError(f"A ball's colour must be a colour's name (red, blue, ...), \"#RRGGBB\" or [red, green, "
                         f"blue], not {written!r}.")


def _line_points(line: dict) -> tuple[list[tuple[float, float]], bool]:
    if "points" in line:
        return [tuple(map(float, p)) for p in line["points"]], bool(line.get("closed", False))
    if "circle" in line:
        c = line["circle"]
        cx, cy = c.get("at", [0, 0])
        r = float(c["radius"])
        return [(cx + r * math.cos(2 * math.pi * i / 96), cy + r * math.sin(2 * math.pi * i / 96))
                for i in range(96)], True
    if "oval" in line:  # two straights joined by half circles, around 'at'
        o = line["oval"]
        cx, cy = o.get("at", [0, 0])
        half, r = float(o["straight"]) / 2, float(o["radius"])
        points = []
        for end, start in ((half, -math.pi / 2), (-half, math.pi / 2)):
            points += [(cx + end + r * math.cos(start + math.pi * i / 48), cy + r * math.sin(start + math.pi * i / 48))
                       for i in range(49)]
        return points, True
    raise RobotFileError("A line in a world file needs 'points' (and 'closed'), a 'circle' or an 'oval'.")


@dataclass
class World:
    name: str
    data: dict
    path: Path

    def text(self) -> str:
        """What the simulator is told: name|seconds:60;robot:x,y,heading,tilt;wall:...;line:...;ball:..."""
        d = self.data
        parts = [f"seconds:{float(d.get('seconds', 60)):g}"]
        if "seed" in d:
            parts.append(f"seed:{int(d['seed'])}")
        robot = d.get("robot", {})
        x, y = robot.get("at", [0, 0])
        parts.append(f"robot:{float(x):g},{float(y):g},{float(robot.get('heading', 0)):g},"
                     f"{float(robot.get('tilt', 0)):g}")
        for wall in d.get("walls", []):
            (x1, y1), (x2, y2) = wall["from"], wall["to"]
            parts.append(f"wall:{x1:g},{y1:g},{x2:g},{y2:g},{float(wall.get('height', 0.3)):g}")
        for line in d.get("lines", []):
            points, closed = _line_points(line)
            numbers = ",".join(f"{px:.5g},{py:.5g}" for px, py in points)
            parts.append(f"line:{float(line.get('width', 0.019)):g},{int(closed)},{numbers}")
        for ball in d.get("balls", []):
            bx, by = ball["at"]
            r, g, b = _colour(ball.get("colour", "red"))
            parts.append(f"ball:{bx:g},{by:g},{float(ball.get('diameter', 0.12)):g},{r},{g},{b}")
        return f"{self.name}|" + ";".join(parts)


def find_world(name: str, program_folder: Path | None = None) -> World:
    path = _find(name, _folders(program_folder, "worlds"))
    if path is None:
        raise RobotFileError(f"There is no world called \"{name}\" to simulate. The worlds Alankar knows are "
                             f"{_listed(_built_in('worlds'))}; a world of your own is a file such as "
                             f"{_file_name(name)} next to the program (see alankar/robots/worlds).")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        world = World(name if not name.lower().endswith(".toml") else path.stem, data, path)
        world.text()  # (checked now, so a mistake in it is found when the program is checked)
    except (OSError, tomllib.TOMLDecodeError, KeyError, TypeError, ValueError) as problem:
        raise RobotFileError(f"The world's file {path.name} can't be read: {problem}") from None
    return world

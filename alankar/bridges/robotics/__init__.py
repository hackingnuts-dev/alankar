"""The robotics pillar's bridge: a robot driven by a program, simulated on Windows or real on a board.

    robot_core.h, .c     what a robot program does and the maths for it, the same on every robot (plain C)
    robot_sim.c          the simulator: the core's hw_ functions for a robot that exists only in the computer
    robotics_bridge.c    the two together, as the bridge functions a Windows program calls (built once into
                         robotics_bridge.obj; it needs only Windows)
    robot_view.c         'show the simulation': the robot and its world in 3D, with raylib (the games pillar's;
                         'alankar install games'), linked only into programs that show it
    robot_esp32.cpp      a real robot's hw_ functions, on an ESP32 (alankar/backend/arduino.py puts it, and the core,
                         into the board's program)
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
CORE = (HERE / "robot_core.h", HERE / "robot_core.c", HERE / "robot_sim.h", HERE / "robot_sim.c")
BRIDGE = HERE / "robotics_bridge.c"
VIEW = HERE / "robot_view.c"
BOARD = HERE / "robot_esp32.cpp"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise", f"/I{HERE}"]


def _together(paths) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in paths)


def bridge_object() -> Path:
    """robotics_bridge.obj (the core and the simulator), built once."""
    from ..build import compile_once
    return compile_once(BRIDGE, FLAGS, fingerprint_extra=_together(CORE))


def view_object() -> Path:
    """robot_view.obj, built once against raylib's header."""
    from ..build import compile_once
    from ..games import raylib_source
    source = raylib_source()
    return compile_once(VIEW, [*FLAGS, f"/I{source}"], fingerprint_extra=_together(
        (HERE / "robot_sim.h", HERE / "robot_core.h", source / "raylib.h")))


def link_inputs(shows: bool = False) -> list:
    """What a program that drives a robot is linked with (and raylib, if it shows the simulation)."""
    found = [bridge_object()]
    if shows:
        from ..games import SYSTEM_LIBRARIES, raylib_library
        found += [view_object(), raylib_library(), *SYSTEM_LIBRARIES]
    return found


def linux_inputs(shows: bool = False) -> list:
    """The core and the simulator, built for Linux by Zig; and 'show the simulation' (robot_view.c, against
    raylib's headers: the program is then linked with raylib for Linux, games.linux_libraries)."""
    from ..linux import compile_bridge
    found = [compile_bridge(BRIDGE, flags=[f"-I{HERE}"], parts=CORE)]
    if shows:
        from ..games import linux_raylib_header_parts, raylib_source
        found.append(compile_bridge(VIEW, flags=[f"-I{HERE}", f"-I{raylib_source()}"],
                                    parts=[HERE / "robot_sim.h", HERE / "robot_core.h", *linux_raylib_header_parts()]))
    return found


# --- a real robot, on a board --------------------------------------------------------------------------------------

def wiring_header(robot, board_key: str) -> str:
    """robot_wiring.h: the pins the robot's file gives for this board, as robot_esp32.cpp's ROB_ macros."""
    wiring = robot.wiring(board_key) or {}
    lines = [f"/* {robot.name}, wired to an {board_key.upper()}: from {robot.path.name}'s [{board_key}] section. */",
             "#pragma once"]
    for motor in ("a", "b"):
        if f"motor_{motor}" in wiring:
            one, two = wiring[f"motor_{motor}"]
            lines += [f"#define ROB_MOTOR_{motor.upper()}1 {int(one)}", f"#define ROB_MOTOR_{motor.upper()}2 {int(two)}"]
    if "encoder_a" in wiring and "encoder_b" in wiring:
        lines += [f"#define ROB_ENCODER_A {int(wiring['encoder_a'])}", f"#define ROB_ENCODER_B {int(wiring['encoder_b'])}"]
    if "distance_trigger" in wiring:
        lines += [f"#define ROB_DISTANCE_TRIGGER {int(wiring['distance_trigger'])}",
                  f"#define ROB_DISTANCE_ECHO {int(wiring['distance_echo'])}"]
    if "line_sensors" in wiring:
        pins = [int(p) for p in wiring["line_sensors"]]
        lines += [f"#define ROB_LINE_COUNT {len(pins)}", f"#define ROB_LINE_PINS {', '.join(map(str, pins))}"]
    if str(wiring.get("gyro", "")).upper().replace("-", "") == "MPU6050":
        lines.append("#define ROB_GYRO_MPU6050 1")
    if str(wiring.get("camera", "")).lower() == "ai thinker":
        lines.append("#define ROB_CAMERA_AI_THINKER 1")
    if "servos" in wiring:
        middle = wiring.get("servo_middle", [0, 0, 0])
        lines += [f"#define ROB_SERVO_PINS {', '.join(str(int(p)) for p in wiring['servos'])}",
                  f"#define ROB_SERVO_MIDDLE {', '.join(f'{float(m):g}' for m in middle)}"]
    return "\n".join(lines) + "\n"


_WIRED = {"wheels": ("motor_a", "motor b"), "camera": ("camera", "a camera"), "arm": ("servos", "the arm's servos"),
          "line sensors": ("line_sensors", "line sensors"), "distance sensor": ("distance_trigger",
                                                                                 "a distance sensor")}


def check_wiring(program, board, path: Path) -> None:
    """A robot program built for a board: the robot's file must say how each part it uses is wired to that board."""
    from ...errors import AlankarError
    from ...reader.tree import RobotStep
    from ...checker.robotics import STEP_NEEDS
    from .pillar import robot_nodes
    robot = program.robot
    if board.key != "esp32":
        raise AlankarError(f"A robot can be built for an ESP32 for now, not the {board.name}.",
                           at=next(robot_nodes(program.sentences)).line,
                           fix=f"Build it for the ESP32: alankar build for esp32 {path.name}")
    wiring = robot.wiring(board.key)
    for node in robot_nodes(program.sentences):
        part = STEP_NEEDS.get(node.op) if isinstance(node, RobotStep) else None
        if part in _WIRED and (wiring is None or _WIRED[part][0] not in wiring):
            raise AlankarError(f"The robot's file ({robot.path.name}) doesn't say how {_WIRED[part][1]} is wired to "
                               f"an ESP32.", at=node.line,
                               why="A real robot's pins come from its file's [esp32] section.",
                               fix=f"Add it to the [esp32] section of {robot.path.name} (see alankar/robots/"
                                   f"rover.toml), or use a robot that has it.")


def place_board_files(robot, board_key: str, folder: Path) -> None:
    """Put the core, the board's hw_ functions and the robot's wiring into the board's program's folder."""
    for source, name in ((HERE / "robot_core.h", "robot_core.h"), (HERE / "robot_core.c", "robot_core.c"),
                         (BOARD, "robot_esp32.cpp")):
        (folder / name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    (folder / "robot_wiring.h").write_text(wiring_header(robot, board_key), encoding="utf-8", newline="\n")

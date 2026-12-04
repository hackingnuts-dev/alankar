"""The robotics pillar: robots driven in the simulator, and the same programs built for an ESP32.

Checked against what doesn't depend on the core's own sums: where the simulator says the robot really is (its
'true' x, y and heading, which the program can't use to steer), the arm's joint angles put through forward
kinematics here in Python, the world's own measurements (the wall is 1.5 metres ahead), and C's own list of
readings. Every simulated world is seeded, so each run is the same."""

import math
import re
import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build, check_source
from alankar.errors import AlankarError

ROBOTICS = Path(__file__).parent.parent / "alankar" / "bridges" / "robotics"
EXAMPLES = Path(__file__).parent.parent / "examples" / "robots"


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True, arguments=(), env=None) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe), *arguments], capture_output=True, timeout=300, cwd=tmp_path, env=env)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def numbers(lines) -> list[float]:
    return [float(line) for line in lines]


def test_the_readings_are_in_the_same_order_as_the_cores():
    from alankar.bridges.robotics.pillar import READINGS
    header = (ROBOTICS / "robot_core.h").read_text(encoding="utf-8")
    block = header[header.index("enum {\n    ROB_DISTANCE"):]
    block = block[:block.index("ROB_READINGS")]
    block = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    names = re.findall(r"ROB_([A-Z_]+)", block)
    assert [n.lower().replace("_", " ") for n in names] == [r if r != "clock" else "time" for r in READINGS]


# --- driving --------------------------------------------------------------------------------------------------------

def test_moving_and_turning_end_where_asked(tmp_path):
    lines = numbers(run('use the robot "rover"\nsimulate the world "empty"\n'
                        "move forward 2 metres\nshow the robot's true x\nshow the robot's true y\n"
                        "turn left 90 degrees\nshow the robot's true heading\nshow the robot's heading\n"
                        "move backward 50 centimetres at quarter speed\nshow the robot's true y\n", tmp_path))
    x, y, true_heading, heading, y_after = lines
    assert abs(x - 2) < 0.02 and abs(y) < 0.03
    assert abs(true_heading - 90) < 1.5 and abs(heading - 90) < 0.5
    assert abs((y_after - y) + 0.5) < 0.02  # (backward, after turning left: towards -y)


def test_the_position_estimate_follows_the_truth(tmp_path):
    """Wheels and gyroscope together (a Kalman filter): after a square, the estimate is close to the truth."""
    lines = numbers(run('use the robot "rover"\nsimulate the world "empty"\nrepeat 4 times:\n'
                        "    move forward 1 metre\n    turn left 90 degrees\n"
                        "show the robot's x\nshow the robot's true x\nshow the robot's y\nshow the robot's true y\n"
                        "show the robot's heading\nshow the robot's true heading\n", tmp_path))
    x, tx, y, ty, h, th = lines
    assert math.hypot(x - tx, y - ty) < 0.05
    assert abs(h - th) < 1.5
    assert math.hypot(tx, ty) < 0.15  # (a square: back near where it started)


def test_a_motor_turns_one_wheel(tmp_path):
    lines = numbers(run('use the robot "rover"\nsimulate the world "empty"\n'
                        "turn motor A forward at half speed\nwait 1 second\nstop motor A\n"
                        "show the robot's left wheel\nshow the robot's right wheel\n"
                        "turn motor B backward\nwait 1 second\nstop the motors\nshow the robot's right wheel\n",
                        tmp_path))
    left, right, right_after = lines
    assert 0.15 < left < 0.3 and abs(right) < 0.005
    assert right_after < -0.15


def test_milestone_1_stopping_before_the_wall(tmp_path):
    source = (EXAMPLES / "stop_at_wall.alk").read_text(encoding="utf-8").replace("show the simulation\n", "")
    source += "show the robot's true x\n"
    lines = run(source, tmp_path)
    assert lines[0].startswith("Something is ") and "stopping" in lines[0]
    gap = float(re.search(r"stopped ([\d.]+) centimetres", lines[1]).group(1))
    true_x = float(lines[2])
    assert 5 < gap < 10
    # the wall's face is 1.48 metres ahead (1.5, less half its thickness) and the sensor 0.08 in front of the middle
    assert abs((1.48 - 0.08 - true_x) * 100 - gap) < 1.5


def test_milestone_2_following_the_line(tmp_path):
    source = (EXAMPLES / "follow_the_line.alk").read_text(encoding="utf-8").replace("show the simulation\n", "")
    lines = run(source, tmp_path)
    assert lines[1] == "It lost sight of the line 0 times out of 4000."
    gone = float(re.search(r"and ([\d.]+) metres", lines[0]).group(1))
    assert 7.2 < gone < 8.5  # (more than once round the 7.1 metre track)


def test_following_the_line_stays_on_it(tmp_path):
    """The oval's straights are y = -0.5 and 0.5, from x = -1 to 1: wherever the robot is, it is near the line.
    (The robot starts at 0, -0.5, and 'true x' and 'true y' are from where it started.)"""
    lines = run('use the robot "rover"\nsimulate the world "oval track"\nrepeat 20 times:\n'
                "    follow the line for 1 seconds\n"
                '    show the robot\'s true x joined with " " joined with the robot\'s true y\n', tmp_path)
    for line in lines:
        x, y = map(float, line.split())
        y -= 0.5
        if abs(x) <= 1:
            off = abs(abs(y) - 0.5)
        else:
            off = abs(math.hypot(x - math.copysign(1, x), y) - 0.5)
        assert off < 0.03, line


def test_milestone_3_finding_the_red_ball(tmp_path):
    source = (EXAMPLES / "find_the_red_ball.alk").read_text(encoding="utf-8").replace("show the simulation\n", "")
    source += "show the robot's true x\nshow the robot's true y\n"
    lines = run(source, tmp_path)
    assert lines[0].startswith("Found the red ball")
    direction = float(re.search(r"\((-?[\d.]+) degrees off", lines[1]).group(1))
    assert abs(direction) < 5
    x, y = float(lines[2]), float(lines[3])
    assert math.hypot(x - 0.6, y - 1.6) < 0.4  # (the red ball, not the blue one at 2, -0.5)


def test_a_ball_that_isnt_there_isnt_found(tmp_path):
    lines = run('use the robot "camera rover"\nsimulate the world "red ball"\n'
                "find the green ball in the camera\nshow the green ball was found\n"
                "find the red ball in the camera\nshow the red ball was found\n", tmp_path)
    assert lines == ["no", "no"]  # (the red ball is off to the left at the start: out of the camera's view)


def test_milestone_4_the_hand_goes_to_the_point(tmp_path):
    """The joint angles it gives, put through the arm's forward kinematics here, reach the point asked for."""
    source = (EXAMPLES / "reach.alk").read_text(encoding="utf-8").replace("show the simulation\n", "")
    source += "show the base's angle\nshow the shoulder's angle\nshow the elbow's angle\n"
    for point in ((20, 0, 15), (15, 10, 5), (-10, 12, 25)):
        lines = run(source, tmp_path, arguments=[str(p) for p in point])
        base, shoulder, elbow = (math.radians(float(v)) for v in lines[-3:])
        upper, fore, height = 15, 15, 10
        reach = upper * math.cos(shoulder) + fore * math.cos(shoulder + elbow)
        hand = (reach * math.cos(base), reach * math.sin(base),
                height + upper * math.sin(shoulder) + fore * math.sin(shoulder + elbow))
        assert math.dist(hand, point) < 0.3, (point, hand)


def test_moving_one_joint(tmp_path):
    lines = numbers(run('use the robot "arm"\nmove the arm to 45 degrees\nmove the elbow to minus 30 degrees\n'
                        "show the base's angle\nshow the elbow's angle\n", tmp_path))
    assert abs(lines[0] - 45) < 0.2 and abs(lines[1] + 30) < 0.2


def test_a_point_the_arm_cant_reach_is_explained(tmp_path):
    lines = run('use the robot "arm"\nmove the hand to 50, 0, 10\n', tmp_path, ok=False)
    assert "The hand can't reach 50, 0, 10 centimetres: it reaches from 0.0 to 30.0 centimetres" in "\n".join(lines)


def test_balancing_holds_it_up_and_without_it_it_falls(tmp_path):
    lines = numbers(run('use the robot "balancer"\nsimulate the world "flat"\nhold the robot level\n'
                        "wait 3 seconds\nshow the robot's true tilt\nmove forward 1 metre at quarter speed\n"
                        "wait 2 seconds\nshow the robot's true tilt\nshow the robot's true x\n", tmp_path))
    assert abs(lines[0]) < 3 and abs(lines[1]) < 3
    assert 0.85 < lines[2] < 1.2
    fallen = numbers(run('use the robot "balancer"\nsimulate the world "flat"\nwait 3 seconds\n'
                         "show the robot's true tilt\n", tmp_path, name="unheld"))
    assert abs(fallen[0]) > 60


def test_watching_and_deadlines(tmp_path):
    """A 'when' is checked while a step takes time, once each time it becomes true; 'every' keeps a loop's beat."""
    lines = run('use the robot "rover"\nsimulate the world "wall"\ntimes is 0\n'
                "when something is closer than 50 centimetres:\n    add 1 to times\n    stop the motors\n"
                "drive forward at half speed\nrepeat 500 times:\n    this must run every 10 milliseconds\n"
                "read the distance sensor\nshow times\nshow distance\nshow the robot's missed deadlines\nshow the robot's clock\n",
                tmp_path)
    assert lines[0] == "1"
    assert 40 < float(lines[1]) < 50
    assert lines[2] == "0"
    assert 5 < float(lines[3]) < 6


def test_the_simulation_is_the_same_every_run(tmp_path):
    source = ('use the robot "rover"\nsimulate the world "oval track"\nfollow the line for 5 seconds\n'
              "show the robot's true x\nshow the robot's true y\n")
    assert run(source, tmp_path) == run(source, tmp_path, name="again")


def test_the_simulation_shown_in_3d(tmp_path):
    from alankar.bridges.games import RaylibMissing, raylib_source
    try:
        raylib_source()
    except RaylibMissing:
        pytest.skip("the games pillar (raylib) is not installed")
    import os
    shot = tmp_path / "view.png"
    env = {**os.environ, "ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_SCREENSHOT": str(shot)}
    run('use the robot "camera rover"\nsimulate the world "red ball"\nshow the simulation\n'
        "turn left 30 degrees\nfind the red ball in the camera\n", tmp_path, env=env)
    assert shot.exists() and shot.stat().st_size > 10_000


# --- mistakes -------------------------------------------------------------------------------------------------------

def test_mistakes_are_explained():
    assert "Which robot is this for?" in problem("move forward 2 metres\n")
    assert 'There is no robot called "tank"' in problem('use the robot "tank"\nstop the motors\n')
    assert 'There is no world called "moon"' in problem('use the robot "rover"\nsimulate the world "moon"\n')
    assert 'The robot "rover" has no arm' in problem('use the robot "rover"\nmove the hand to 20, 0, 15\n')
    assert 'The robot "arm" has no wheels' in problem('use the robot "arm"\nmove forward 1 metre\n')
    assert 'The robot "rover" doesn\'t balance' in problem('use the robot "rover"\nhold the robot level\n')
    assert "I don't know the colour 'sky'" in problem('use the robot "rover"\nfind the sky ball in the camera\n')
    assert "can't be told apart" in problem('use the robot "rover"\nfind the white ball in the camera\n')
    assert "Nothing looks for a red ball" in problem('use the robot "rover"\ndrive towards the red ball\n')
    assert "belongs inside a loop" in problem('use the robot "rover"\nthis must run every 10 milliseconds\n')
    assert "names a second" in problem('use the robot "rover"\nuse the robot "arm"\n')
    assert "named after this line uses it" in problem('stop the motors\nuse the robot "rover"\n')
    assert "named in quotes" in problem('name is "rover"\nuse the robot name\n')
    assert "needs a number" in problem('use the robot "rover"\nturn left "far" degrees\n')


def test_names_that_are_ordinary_words_still_work(tmp_path):
    lines = run('robot is "R2"\nhand is 3\nline is "a line"\nshow robot\nshow hand plus 1\nshow line\n', tmp_path)
    assert lines == ["R2", "4", "a line"]


def test_only_for_windows_or_a_board():
    from alankar.compiler import translate
    with pytest.raises(AlankarError, match="built for Windows .in the simulator. or for a board"):
        translate(check_source('use the robot "rover"\nmove forward 1 metre\n'), target="web")


def test_the_examples_have_no_mistakes():
    for example in sorted(EXAMPLES.glob("*.alk")):
        assert not analyse(example.read_text(encoding="utf-8"), path=example).problems, example.name


# --- a real robot: an ESP32 -----------------------------------------------------------------------------------------

def _board_build(tmp_path, source, name="robot", compile_it=False, board="esp32"):
    from alankar.backend.arduino import build_for_arduino
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    return build_for_arduino(source, program, board=board, compile_it=compile_it)


def test_a_robot_program_for_an_esp32(tmp_path):
    source = (EXAMPLES / "stop_at_wall.alk").read_text(encoding="utf-8")
    made = _board_build(tmp_path, source)
    folder = made.sketch.parent
    sketch = made.sketch.read_text(encoding="utf-8")
    assert '#include "robot_core.h"' in sketch and "rob_use(" in sketch and "rob_watch(" in sketch
    assert "rob_world" not in sketch and "rob_show" not in sketch  # (the simulator's own sentences are left out)
    assert {"robot_core.c", "robot_core.h", "robot_esp32.cpp", "robot_wiring.h"} <= {p.name for p in folder.iterdir()}
    wiring = (folder / "robot_wiring.h").read_text(encoding="utf-8")
    for line in ("ROB_MOTOR_A1 25", "ROB_MOTOR_B2 14", "ROB_ENCODER_A 35", "ROB_DISTANCE_TRIGGER 5",
                 "ROB_DISTANCE_ECHO 18", "ROB_LINE_PINS 36, 39, 32", "ROB_GYRO_MPU6050 1"):
        assert f"#define {line}" in wiring
    arm = _board_build(tmp_path, (EXAMPLES / "reach.alk").read_text(encoding="utf-8"), name="reach")
    assert "#define ROB_SERVO_PINS 13, 12, 14" in (arm.sketch.parent / "robot_wiring.h").read_text(encoding="utf-8")


def test_what_a_board_cant_do_is_explained(tmp_path):
    with pytest.raises(AlankarError, match="doesn't say how a camera is wired to an ESP32"):
        _board_build(tmp_path, 'use the robot "rover"\nfind the red ball in the camera\n')
    with pytest.raises(AlankarError, match="for an ESP32 for now, not the Arduino Uno"):
        _board_build(tmp_path, 'use the robot "rover"\nmove forward 1 metre\n', board="uno")
    with pytest.raises(AlankarError, match="only known in the simulator"):
        _board_build(tmp_path, 'use the robot "rover"\nshow the robot\'s true x\n')


def _have_esp32_tools() -> bool:
    from alankar.backend.arduino import arduino_cli
    from alankar.errors import BuildError
    try:
        cli = arduino_cli()
    except BuildError:
        return False
    done = subprocess.run([cli, "core", "list"], capture_output=True, text=True)
    return "esp32:esp32" in done.stdout


@pytest.mark.skipif(not _have_esp32_tools(), reason="arduino-cli with the esp32 tools is not installed")
def test_the_milestones_compile_for_an_esp32(tmp_path):
    for name in ("stop_at_wall", "find_the_red_ball"):
        made = _board_build(tmp_path, (EXAMPLES / f"{name}.alk").read_text(encoding="utf-8"), name=name,
                            compile_it=True)
        assert made.firmware is not None and made.firmware.exists()

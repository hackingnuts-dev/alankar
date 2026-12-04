"""The robotics pillar's sentences and values, and the core function each becomes.

    use the robot "rover"
    simulate the world "wall"
    when something is closer than 10 centimetres:
        stop the motors
    move forward 2 metres
    show the robot's x

A program drives one robot, described by a file (alankar/robots): in a program built for Windows the robot is
simulated (robot_sim.c), and 'show the simulation' shows it in 3D; built for a board ('alankar build for esp32')
the same steps drive a real one (robot_esp32.cpp). Either way each sentence is one call into the core
(robot_core.c), which does the maths: where the robot is, the arm's angles, balancing, smooth motion.

Steps that take time ('move forward 2 metres', 'wait 1 second' in a robot program, 'follow the line for 10
seconds', 'move the hand to ...') are a loop the translator writes: start the step, then, a tick (10 milliseconds)
at a time, check everything the program is watching for ('when something is closer than ...:') until it is done.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind

NUMBER = "number"      # any number: given to the core as a decimal


@dataclass(frozen=True)
class Operation:
    symbol: str          # rob_<symbol> in the core; alk_rob_<symbol> in the Windows bridge
    takes: tuple
    gives: object        # its answer's kind, or None
    words: str           # how it is written, for messages
    simulator_only: bool = False


OPERATIONS = {
    "world": Operation("world", (Kind.TEXT,), None, "simulate the world", simulator_only=True),
    "use": Operation("use", (Kind.TEXT,), None, "use the robot"),
    "motor": Operation("motor", (Kind.WHOLE, NUMBER), None, "turn motor ... forward"),
    "stop motors": Operation("stop_motors", (), None, "stop the motors"),
    "drive": Operation("drive", (NUMBER, NUMBER), None, "drive forward"),
    "drive towards": Operation("drive_towards", (NUMBER,), None, "drive towards the ... ball"),
    "follow": Operation("follow_line", (), None, "follow the line"),
    "find": Operation("find", (Kind.WHOLE,), None, "find the ... ball in the camera"),
    "found": Operation("found", (), Kind.YES_NO, "the ... ball was found"),
    "line seen": Operation("line_seen", (), Kind.YES_NO, "the line is seen"),
    "level": Operation("hold_level", (), None, "hold the robot level"),
    "reading": Operation("value", (Kind.WHOLE,), Kind.DECIMAL, "the robot's ..."),
    "start wait": Operation("start_wait", (NUMBER,), None, "wait"),
    "start move": Operation("start_move", (NUMBER, NUMBER), None, "move forward"),
    "start turn": Operation("start_turn", (NUMBER,), None, "turn left"),
    "start joint": Operation("start_joint", (Kind.WHOLE, NUMBER), None, "move the arm"),
    "start hand": Operation("start_hand", (NUMBER, NUMBER, NUMBER), None, "move the hand to"),
    "start follow": Operation("start_follow", (NUMBER,), None, "follow the line for"),
    "still going": Operation("still_going", (), Kind.YES_NO, "(a step that takes time)"),
    "every": Operation("every", (NUMBER,), None, "this must run every ... milliseconds"),
    "watch": Operation("watch", (Kind.WHOLE, Kind.WHOLE, NUMBER), Kind.YES_NO, "when something is closer than"),
}

# rob_value's readings, in the order of robot_core.h's enum (a test checks they match): what each is called after
# "the robot's", "the hand's", ... and its unit.
READINGS = ["distance", "x", "y", "heading", "tilt", "speed", "true x", "true y", "true heading", "true tilt",
            "direction", "size", "line", "hand x", "hand y", "hand z", "base", "shoulder", "elbow", "missed",
            "clock", "left wheel", "right wheel"]
READING = {name: i for i, name in enumerate(READINGS)}
SIMULATOR_ONLY = {"true x", "true y", "true heading", "true tilt"}

# How each is written: 'the robot's heading', 'the hand's z', 'the elbow's angle', 'the red ball's direction'.
ROBOT_FIELDS = {"x": "x", "y": "y", "heading": "heading", "tilt": "tilt", "speed": "speed", "true x": "true x",
                "true y": "true y", "true heading": "true heading", "true tilt": "true tilt", "clock": "clock",
                "left wheel": "left wheel", "right wheel": "right wheel", "missed deadlines": "missed"}
HAND_FIELDS = {"x": "hand x", "y": "hand y", "z": "hand z"}
JOINTS = {"base": 1, "shoulder": 2, "elbow": 3}
BALL_FIELDS = {"direction": "direction", "size": "size"}

# Where these are needed, the part of the robot they need (alankar/robots: the robot's file has it).
NEEDS = {"motor": "wheels", "drive": "wheels", "drive towards": "camera", "follow": "line sensors",
         "start follow": "line sensors", "find": "camera", "found": "camera", "start move": "wheels",
         "start turn": "wheels", "start joint": "arm", "start hand": "arm", "level": "balance", "watch":
         "distance sensor", "line seen": "line sensors"}
READING_NEEDS = {"distance": "distance sensor", "tilt": "balance", "true tilt": "balance", "direction": "camera",
                 "size": "camera", "line": "line sensors", "hand x": "arm", "hand y": "arm", "hand z": "arm",
                 "base": "arm", "shoulder": "arm", "elbow": "arm", "x": "wheels", "y": "wheels",
                 "heading": "wheels", "speed": "wheels", "true x": "wheels", "true y": "wheels",
                 "true heading": "wheels", "left wheel": "wheels", "right wheel": "wheels"}

SPEEDS = {"full": 100, "half": 50, "quarter": 25, "slow": 25}
USUAL_SPEED = 50          # percent: 'move forward 2 metres' without 'at ... speed'
MOTORS = {"a": 1, "b": 2}
TICK_MILLISECONDS = 10


def robot_nodes(sentences):
    """Every robotics sentence and value in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import RobotStep, RobotValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (RobotStep, RobotValue)):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from robot_nodes(sentence.body)


def first_robotics_line(sentences):
    return next((node.line for node in robot_nodes(sentences)), None)


def uses_robotics(sentences) -> bool:
    return first_robotics_line(sentences) is not None


def shows_simulation(sentences) -> bool:
    from ...reader.tree import RobotStep
    return any(isinstance(n, RobotStep) and n.op == "show" for n in robot_nodes(sentences))

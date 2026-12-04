"""Checking the robotics pillar's values and sentences (alankar/bridges/robotics/pillar.py).

Before the steps are checked, the program's robot is found ('use the robot "rover"': its description file,
alankar/robots), and its world ('simulate the world "wall"'); a program drives one robot, named before anything
else it does with it. Then each sentence is given values of the kinds it takes, and only asks for what the robot
has: an arm can't 'move forward', and only a robot with a camera can 'find the red ball in the camera'.
"""

from __future__ import annotations

from pathlib import Path

from ..bridges.robotics.pillar import (NEEDS, NUMBER, OPERATIONS, READING_NEEDS, READINGS, SIMULATOR_ONLY,
                                       robot_nodes)
from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
# Each sentence's values: what kind each must be (as the reader made them; the translator then calls the core).
STEP_TAKES = {"motor": (Kind.WHOLE, NUMBER, Kind.WHOLE), "drive": (NUMBER, Kind.WHOLE, Kind.WHOLE),
              "drive towards": (NUMBER,), "move": (NUMBER, NUMBER, Kind.WHOLE), "turn": (NUMBER, Kind.WHOLE),
              "hand": (NUMBER, NUMBER, NUMBER), "joint": (Kind.WHOLE, NUMBER), "follow for": (NUMBER,),
              "every": (NUMBER,), "watch": (NUMBER, Kind.WHOLE)}
STEP_NEEDS = {"motor": "wheels", "drive": "wheels", "drive towards": "camera", "move": "wheels", "turn": "wheels",
              "hand": "arm", "joint": "arm", "level": "balance", "read distance": "distance sensor",
              "find": "camera", "follow": "line sensors", "follow for": "line sensors", "watch": "distance sensor"}
_WORDS = {"motor": "turn motor ...", "drive": "drive forward", "drive towards": "drive towards the ... ball",
          "move": "move forward ...", "turn": "turn left ...", "hand": "move the hand to ...",
          "joint": "move the arm to ...", "follow for": "follow the line for ...",
          "every": "this must run every ... milliseconds", "watch": "when something is closer than ..."}


def _robot_error(problem, line) -> AlankarError:
    return AlankarError(str(problem), at=line, fix="Check the name, or the robot's (or world's) file.")


def prepare(checker, program) -> None:
    """Find the program's robot and world, and number what it watches for."""
    from ..reader.tree import RobotStep, TextLiteral
    from ..robots import RobotFileError, find_robot, find_world
    checker.robot = checker.world = None
    program.robot = program.world = None
    nodes = list(robot_nodes(program.sentences))
    if not nodes:
        return
    steps = [n for n in nodes if isinstance(n, RobotStep)]
    folder = Path(program.folder) if program.folder else None
    for op, saying in (("use", "drives one robot"), ("world", "simulates one world")):
        found = [s for s in steps if s.op == op]
        if len(found) > 1:
            raise AlankarError(f"A program {saying}, but this one names a second.", at=found[1].line,
                               fix="Keep one of them.")
        if found and not any(found[0] is s for s in program.sentences):
            raise AlankarError(f"'{found[0].line.text}' must be written at the left edge, not inside other steps.",
                               at=found[0].line, why="It says what the whole program works with.",
                               fix="Move it to the top of the program, at the left edge.")
        if found and not isinstance(found[0].values[0], TextLiteral):
            raise AlankarError("The robot and the world are named in quotes, written out.", at=found[0].line,
                               why="They are found when the program is built (their files say what is there).",
                               fix='Write it as: use the robot "rover"', span=found[0].values[0].span)
    uses = [s for s in steps if s.op == "use"]
    if not uses:
        raise AlankarError("Which robot is this for?", at=nodes[0].line,
                           why="A robot program starts by naming its robot: its file says what it has (wheels, "
                               "sensors, an arm) and how it is wired.",
                           fix='Add \'use the robot "rover"\' at the top (or "camera rover", "arm", "balancer").')
    use = uses[0]
    try:
        checker.robot = program.robot = find_robot(use.values[0].value, folder)
    except RobotFileError as problem:
        raise _robot_error(problem, use.line) from None
    worlds = [s for s in steps if s.op == "world"]
    if worlds:
        try:
            checker.world = program.world = find_world(worlds[0].values[0].value, folder)
        except RobotFileError as problem:
            raise _robot_error(problem, worlds[0].line) from None
    early = next((n for n in nodes if n.line.number < use.line.number and not n.line.file
                  and not (isinstance(n, RobotStep) and n.op == "world")), None)
    if early is not None and not use.line.file:
        raise AlankarError("The robot is named after this line uses it.", at=early.line,
                           fix=f"Move '{use.line.text}' to the top of the program.")
    watchers = [s for s in steps if s.op == "watch"]
    if len(watchers) > 64:
        raise AlankarError("A program can watch for at most 64 things.", at=watchers[64].line)
    for number, watcher in enumerate(watchers):
        watcher.watcher = number


_PARTS = {"wheels": "wheels", "arm": "an arm", "camera": "a camera", "line_sensors": "line sensors",
          "distance_sensor": "a distance sensor", "balance": "two wheels to balance on"}  # (and what it lacks, below)


def _robots_with(part: str) -> str:
    from ..robots import HERE, find_robot
    names = []
    for path in sorted(HERE.glob("*.toml")):
        robot = find_robot(path.stem)
        if robot.has(part):
            names.append(f'"{path.stem.replace("_", " ")}"')
    return " or ".join(names) or "one that has it"


def _has(checker, part: str, line, what: str) -> None:
    robot = checker.robot
    if robot is not None and not robot.has(part):
        name = robot.path.stem.replace("_", " ")
        lacks = ("doesn't balance on two wheels" if part == "balance" else
                 f"has no {_PARTS[part].removeprefix('an ').removeprefix('a ')}")
        raise AlankarError(f"The robot \"{name}\" {lacks}, so it can't {what}.", at=line, why=f"Its file ({robot.path.name}) says what it has.",
                           fix=f"Use a robot with {_PARTS[part]} ({_robots_with(part)}), or leave this out.")


def _number(checker, value, line, words: str, whole: bool = False) -> None:
    from .checker import a
    given = checker.kind_of(value)
    if (given in NUMBERS) if not whole else given is Kind.WHOLE:
        return
    written = line.text_at(value.span) if value.span else "this"
    raise AlankarError(f"'{words}' needs a number here, but '{written}' is {a(given)}.", at=line,
                       fix="Give it a number.", span=value.span)


def _colour(name: str, line) -> int:
    """A colour that can be found in a picture: its 0xRRGGBB."""
    from ..bridges.games.pillar import COLOURS
    if name not in COLOURS:
        raise AlankarError(f"I don't know the colour '{name}'.", at=line,
                           why="A ball's colour is one of the colour names: red, green, blue, yellow, orange, "
                               "purple, pink, cyan, magenta, ...",
                           fix="Use one of those.")
    r, g, b = COLOURS[name]
    if max(r, g, b) == 0 or (max(r, g, b) - min(r, g, b)) / max(r, g, b) < 0.45:
        raise AlankarError(f"A {name} ball can't be told apart from the floor and the walls.", at=line,
                           why="The camera finds a ball by its colour, so the colour must be a strong one: not "
                               "white, black, grey or brown.",
                           fix="Use a ball of a strong colour, such as red, blue or green.")
    return (r << 16) | (g << 8) | b


def check_step(checker, step) -> None:
    line = step.line
    if step.op in ("use", "world"):
        return  # (found by prepare)
    if step.op == "show":
        return
    if step.op in STEP_NEEDS:
        _has(checker, STEP_NEEDS[step.op].replace(" ", "_"), line, f"'{line.text.rstrip(':')}'")
    for value, wanted in zip(step.values, STEP_TAKES.get(step.op, ())):
        _number(checker, value, line, _WORDS[step.op], whole=wanted is Kind.WHOLE)
    if step.op in ("find", "drive towards"):
        step.colour = _colour(step.values[-1] if step.op == "find" else step.values[1], line)
    if step.op == "drive towards" and not _finds(checker, step.values[1]):
        raise AlankarError(f"Nothing looks for a {step.values[1]} ball.", at=line,
                           why="'drive towards the red ball' steers towards where the camera last found it.",
                           fix=f"Find it first: 'find the {step.values[1]} ball in the camera'.")
    if step.op == "every" and not checker.loops:
        raise AlankarError("'this must run every ...' belongs inside a loop.", at=line,
                           why="It waits until it is time for the loop to go round again.",
                           fix="Put it at the top of the steps of 'repeat forever:' (or another loop).")
    if step.op == "level" and checker.robot is not None and checker.robot.kind != "balancing":
        raise AlankarError(f"The robot \"{checker.robot.key}\" stands up on its own, so it isn't held level.",
                           at=line, why="'hold the robot level' balances a robot on two wheels (the balancer).",
                           fix="Leave it out, or use the robot \"balancer\".")
    if step.op == "read distance":
        checker.give(step.name, Kind.DECIMAL, line, step.name_span)
        checker.something.add(step.name)
        checker._asked.discard(step.name)
    if step.op == "watch":
        before = set(checker.given)
        checker.depth += 1
        try:
            checker.check_steps(step.body)
        finally:
            checker.depth -= 1
        checker.given = before


def _finds(checker, colour: str) -> bool:
    from ..reader.tree import RobotStep
    return any(isinstance(n, RobotStep) and n.op == "find" and n.values[0] == colour
               for n in robot_nodes(checker.program_sentences))


def kind_of_value(checker, expr):
    line = expr.line
    if checker.robot is None:
        raise AlankarError("Which robot is this for?", at=line,
                           fix='Add \'use the robot "rover"\' at the top of the program.', span=expr.span)
    if expr.op == "reading":
        name = READINGS[expr.values[0].value]
        if name in READING_NEEDS:
            _has(checker, READING_NEEDS[name].replace(" ", "_"), line, f"tell '{line.text_at(expr.span)}'")
        if len(expr.values) > 1 and not _finds(checker, expr.values[1]):
            raise AlankarError(f"Nothing looks for a {expr.values[1]} ball.", at=line,
                               fix=f"Find it first: 'find the {expr.values[1]} ball in the camera'.", span=expr.span)
        return Kind.WHOLE if name == "missed" else Kind.DECIMAL
    if expr.op == "found":
        _has(checker, "camera", line, "find a ball")
        if not _finds(checker, expr.values[0]):
            raise AlankarError(f"Nothing looks for a {expr.values[0]} ball.", at=line,
                               fix=f"Find it first: 'find the {expr.values[0]} ball in the camera'.", span=expr.span)
        return Kind.YES_NO
    if expr.op == "line seen":
        _has(checker, "line_sensors", line, "see a line")
        return Kind.YES_NO
    return OPERATIONS[expr.op].gives


def simulator_only(expr) -> bool:
    return expr.op == "reading" and READINGS[expr.values[0].value] in SIMULATOR_ONLY

"""Reading the robotics pillar's values and sentences (alankar/bridges/robotics/pillar.py).

Values:
    the distance sensor's reading             centimetres to the nearest thing ahead
    the robot's x, y, heading, tilt, speed, clock (and, in the simulator, its true x, true y, true heading, true tilt)
    the hand's x, y, z                        the arm's hand, in centimetres
    the base's angle, the shoulder's angle, the elbow's angle
    the line's position                       -100 (far left) to 100 (far right); 'the line is seen'
    the red ball was found                    after 'find the red ball in the camera'; 'the red ball's direction'
                                              (degrees to the right) and 'the red ball's size' (percent of the width)
    the missed deadlines

Sentences (patterns/core.patterns: 'robot'): see build_robot.
"""

from __future__ import annotations

from ..errors import AlankarError
from .lexer import SourceLine, TokenKind
from .tree import NumberLiteral, RobotStep, RobotValue, TextLiteral


def _reading(parser, start: int, name: str) -> RobotValue:
    from ..bridges.robotics.pillar import READING
    span = parser.span(start)
    return RobotValue(parser.line, "reading", [NumberLiteral(parser.line, READING[name], span=span,
                                                             written=str(READING[name]))], span=span)


def _owner(parser, *words: str) -> bool:
    """'the robot's' (the words, then 's)."""
    after = parser.i + len(words)
    return parser.at(*words) and after < len(parser.tokens) and parser.tokens[after].kind is TokenKind.POSSESSIVE


def _field(parser, fields: dict) -> str | None:
    """After 's: one of these fields (of one or two words), taken; None (nothing taken) if none is there."""
    for written, name in sorted(fields.items(), key=lambda f: -len(f[0].split())):
        if parser.at(*written.split()):
            parser.i += len(written.split())
            return name
    return None


def _colour_words(parser) -> list[str] | None:
    """'red' or 'sky blue' before 'ball' (the words, not yet taken); None if 'ball' doesn't follow."""
    for n in (1, 2):
        words = [parser.word(k) for k in range(n)]
        if all(words) and parser.word(n) == "ball":
            return words
    return None


def robot_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    from ..bridges.robotics.pillar import BALL_FIELDS, HAND_FIELDS, JOINTS, ROBOT_FIELDS
    if parser.word() != "the":
        return None
    line = parser.line
    for owner, fields in (("distance sensor", {"reading": "distance"}), ("robot", ROBOT_FIELDS),
                          ("hand", HAND_FIELDS), ("line", {"position": "line"}),
                          *((joint, {"angle": joint}) for joint in JOINTS)):
        words = ("the", *owner.split())
        if _owner(parser, *words):
            saved = parser.i
            parser.i += len(words) + 1
            name = _field(parser, fields)
            if name is None:
                parser.i = saved
                return None
            return _reading(parser, start, name)
    if parser.at("the", "line", "is", "seen"):
        parser.i += 4
        return RobotValue(line, "line seen", [], span=parser.span(start))
    if parser.at("the", "missed", "deadlines"):
        parser.i += 3
        return _reading(parser, start, "missed")
    saved = parser.i
    parser.i += 1
    colour = _colour_words(parser)
    if colour is not None:
        parser.i += len(colour) + 1  # (and 'ball')
        if parser.at("was", "found"):
            parser.i += 2
            return RobotValue(line, "found", [" ".join(colour)], span=parser.span(start))
        if parser.i < len(parser.tokens) and parser.tokens[parser.i].kind is TokenKind.POSSESSIVE:
            parser.i += 1
            name = _field(parser, BALL_FIELDS)
            if name is not None:
                found = _reading(parser, start, name)
                found.values.append(" ".join(colour))
                return found
    parser.i = saved
    return None


# --- sentences ----------------------------------------------------------------------------------------------------

def _words(line: SourceLine) -> list[str]:
    return [t.value for t in line.tokens if t.kind is TokenKind.WORD]


def _number(line: SourceLine, value: float, token) -> NumberLiteral:
    return NumberLiteral(line, value, span=token.span, written=f"{value:g}")


def _value(line: SourceLine, tokens):
    from .values import read_value
    return read_value(tokens, line)


def _speed(line: SourceLine, tokens):
    """'half', 'full', 'quarter', 'slow' or 'N percent' (from 'at ... speed') as a percent."""
    from ..bridges.robotics.pillar import SPEEDS
    words = [t.value for t in tokens]
    if len(words) == 1 and words[0] in SPEEDS:
        return _number(line, SPEEDS[words[0]], tokens[0])
    if len(words) >= 2 and words[-1] == "percent":
        return _value(line, tokens[:-1])
    raise AlankarError("I can't tell how fast that is.", at=line,
                       why="A speed is written 'at half speed', 'at full speed', 'at quarter speed' or "
                           "'at 30 percent speed'.",
                       fix="Write one of those.")


def _usual_speed(line: SourceLine) -> NumberLiteral:
    from ..bridges.robotics.pillar import USUAL_SPEED
    return _number(line, USUAL_SPEED, line.tokens[-1])


_UNITS = {"metres": 1, "metre": 1, "meters": 1, "meter": 1, "centimetres": 0.01, "centimetre": 0.01,
          "centimeters": 0.01, "centimeter": 0.01, "millimetres": 0.001, "millimetre": 0.001}


def _metres(line: SourceLine, tokens):
    """'2 metres', '30 centimetres': in metres."""
    from .tree import BinaryOp
    unit = tokens[-1].value if tokens and tokens[-1].kind is TokenKind.WORD else None
    if unit not in _UNITS or len(tokens) < 2:
        raise AlankarError("How far? Say it in metres or centimetres.", at=line,
                           why="A distance needs its unit: 'move forward 2 metres', 'move backward 30 "
                               "centimetres'.",
                           fix="Add 'metres' or 'centimetres' after the number.")
    amount = _value(line, tokens[:-1])
    if _UNITS[unit] == 1:
        return amount
    return BinaryOp(line, "times", amount, _number(line, _UNITS[unit], tokens[-1]), "times", span=amount.span)


def _commas(tokens) -> list[list]:
    parts, part, depth = [], [], 0
    for token in tokens:
        depth += token.kind is TokenKind.LEFT_BRACKET
        depth -= token.kind is TokenKind.RIGHT_BRACKET
        if token.kind is TokenKind.COMMA and depth == 0:
            parts.append(part)
            part = []
        else:
            part.append(token)
    parts.append(part)
    return parts


def _motor(line: SourceLine, captured) -> NumberLiteral:
    from ..bridges.robotics.pillar import MOTORS
    token = captured["name"][0]
    if token.value.lower() not in MOTORS:
        raise AlankarError(f"There is no motor {token.value}.", at=line,
                           why="A robot's motors are A (its left wheel) and B (its right).",
                           fix="Write 'motor A' or 'motor B'.")
    return _number(line, MOTORS[token.value.lower()], token)


def build_robot(line: SourceLine, captured, patterns) -> RobotStep:
    """A robot doing something (the 'robot' sentences)."""
    from ..bridges.robotics.pillar import JOINTS
    words = _words(line)
    speed = (lambda slot: _speed(line, captured[slot]) if slot in captured else _usual_speed(line))
    one, minus = _number(line, 1, line.tokens[0]), _number(line, -1, line.tokens[0])
    match words[:2]:
        case ["use", "the"]:
            return RobotStep(line, "use", [_value(line, captured["value"])])
        case ["simulate", "the"]:
            return RobotStep(line, "world", [_value(line, captured["value"])])
        case ["show", "the"]:
            return RobotStep(line, "show", [])
        case ["turn", "motor"]:
            sign = one if words[3] == "forward" else minus
            return RobotStep(line, "motor", [_motor(line, captured), speed("value") if "value" in captured else
                                             _number(line, 100, line.tokens[-1]), sign])
        case ["stop", "motor"]:
            return RobotStep(line, "motor", [_motor(line, captured), _number(line, 0, line.tokens[-1]), one])
        case ["stop", "the"]:
            return RobotStep(line, "stop motors", [])
        case ["drive", "towards"]:
            colour = " ".join(t.value for t in captured["words"])
            return RobotStep(line, "drive towards", [speed("value"), colour])
        case ["drive", way] | ["spin", way]:
            signs = {"forward": (one, one), "backward": (minus, minus), "left": (minus, one), "right": (one, minus)}
            return RobotStep(line, "drive", [speed("value"), *signs[way]])
        case ["move", "forward" | "backward" as way]:
            return RobotStep(line, "move", [_metres(line, captured["value"]),
                                            speed("value2"), one if way == "forward" else minus])
        case ["turn", "left" | "right" as way]:
            return RobotStep(line, "turn", [_value(line, captured["value"]), one if way == "left" else minus])
        case ["move", "the"] if words[2] == "hand":
            tokens = list(captured["value"])
            if tokens and tokens[-1].kind is TokenKind.WORD and tokens[-1].value in ("centimetres", "centimeters"):
                tokens = tokens[:-1]
            parts = _commas(tokens)
            if len(parts) != 3 or not all(parts):
                raise AlankarError("Where should the hand go?", at=line,
                                   why="A point is three numbers, in centimetres: how far forward, how far to the "
                                       "left, and how high: 'move the hand to 20, 0, 15'.",
                                   fix="Give the three numbers, with commas between them.")
            return RobotStep(line, "hand", [_value(line, part) for part in parts])
        case ["move", "the"]:
            joint = "base" if words[2] == "arm" else words[2]
            if joint not in JOINTS:
                raise AlankarError(f"The arm has no {words[2]}.", at=line,
                                   why="Its joints are its base (which turns it round), shoulder and elbow; 'move "
                                       "the arm to 90 degrees' turns its base.",
                                   fix="Write 'move the base', 'move the shoulder' or 'move the elbow'.")
            return RobotStep(line, "joint", [_number(line, JOINTS[joint], line.tokens[2]),
                                             _value(line, captured["value"])])
        case ["hold", "the"]:
            return RobotStep(line, "level", [])
        case ["read", "the"]:
            if "name" not in captured:  # ('read the distance sensor': its reading is called distance)
                return RobotStep(line, "read distance", [], name="distance", name_span=None)
            name = captured["name"][0]
            return RobotStep(line, "read distance", [], name=name.value, name_span=name.span)
        case ["find", "the"]:
            return RobotStep(line, "find", [" ".join(t.value for t in captured["words"])])
        case ["follow", "the"]:
            if "value" in captured:
                return RobotStep(line, "follow for", [_value(line, captured["value"])])
            return RobotStep(line, "follow", [])
        case ["this", "must"]:
            return RobotStep(line, "every", [_value(line, captured["value"])])
        case ["when", "something"]:
            return RobotStep(line, "watch", [_value(line, captured["value"]),
                                             one if words[3] == "closer" else _number(line, 0, line.tokens[3])])
    raise AlankarError("I don't know this robot sentence.", at=line)  # (the table and this disagree)


BUILDERS = {"robot": build_robot}

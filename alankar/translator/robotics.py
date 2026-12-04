"""Translating the robotics pillar: each sentence is one call into the core (robot_core.c), through the Windows
bridge (alankar_rob_...) or, for a board, straight into the core copied into the board's program (the Arduino back
end writes robot_<name> text tools as rob_<name>(...) calls).

A step that takes time becomes a loop:

        start the step                       (rob_start_move, rob_start_wait, ...)
    top:
        still going? (lets one tick pass)    if not, go to end
        for each 'when something is ...:' written before it, in this group of steps or around it:
            if it has just become true: its steps
        go to top
    end:

so what a program watches for is checked every tick, whatever it is waiting for. A 'when' is also checked where it
is written, and at each 'this must run every ...' after it. Its own steps don't check the others (or themselves)."""

from __future__ import annotations

from ..bridges.robotics.pillar import OPERATIONS, READING, NUMBER
from ..errors import AlankarError
from ..kinds import Kind
from . import instructions as ins
from .instructions import Constant


def _call(t, op: str, *given):
    operation = OPERATIONS[op]
    made = []
    for value, wanted in zip(given, operation.takes):
        made.append(t.as_kind(value, Kind.DECIMAL) if wanted is NUMBER else value)
    if t.target == "arduino":
        target = t.temporary(operation.gives or Kind.YES_NO)
        t.out.append(ins.TextTool(target, "robot_" + operation.symbol, tuple(made)))
    else:
        target = t.temporary(operation.gives) if operation.gives is not None else None
        t.out.append(ins.CallBridge(target, "alk_rob_" + operation.symbol, tuple(made)))
    t.after_risky()  # (the hand can't reach there, the robot is stuck, ...)
    return target


def _number(t, expr):
    return t.as_kind(t.value(expr), Kind.DECIMAL)


def _times(t, left, right):
    """left times right, as decimals."""
    target = t.temporary(Kind.DECIMAL)
    t.out.append(ins.Calculate(target, "times", t.as_kind(left, Kind.DECIMAL), t.as_kind(right, Kind.DECIMAL)))
    return target


def _watch_checks(t) -> None:
    """Check each 'when something is ...' in force here (its steps, if it has just become true)."""
    watchers = list(getattr(t, "robot_watchers", []))
    if not watchers:
        return
    t.robot_watchers = []  # (a watcher's own steps don't check the watchers)
    try:
        for watcher in watchers:
            cm, closer = watcher.values
            yes, no = t.label(), t.label()
            became = _call(t, "watch", Constant(Kind.WHOLE, watcher.watcher), t.value(closer), _number(t, cm))
            t.out.append(ins.Branch(became, yes, no))
            t.out.append(ins.Label(yes))
            t.steps(watcher.body)
            t.out.append(ins.Label(no))
    finally:
        t.robot_watchers = watchers


def _until_done(t) -> None:
    """The loop after starting a step that takes time."""
    top, going, end = t.label(), t.label(), t.label()
    t.out.append(ins.Label(top))
    still = _call(t, "still going")
    t.out.append(ins.Branch(still, going, end))
    t.out.append(ins.Label(going))
    _watch_checks(t)
    t.out.append(ins.Jump(top))
    t.out.append(ins.Label(end))


def wait(t, seconds) -> None:
    """'wait 2 seconds' in a robot program: time passes for the robot too (and what it watches for is checked)."""
    _call(t, "start wait", _number(t, seconds))
    _until_done(t)


def step(t, sentence) -> None:
    v = sentence.values
    match sentence.op:
        case "use":
            if t.target != "arduino" and t.world is not None:
                _call(t, "world", Constant(Kind.TEXT, t.world.text()))
            _call(t, "use", Constant(Kind.TEXT, t.robot.description()))
        case "world":
            pass  # (given to the simulator with 'use the robot ...'; a board has its own world)
        case "show":
            if t.target != "arduino":
                t.out.append(ins.CallBridge(None, "alk_rob_show", ()))
                t.after_risky()
        case "motor":
            _call(t, "motor", t.value(v[0]), _times(t, t.value(v[1]), t.value(v[2])))
        case "stop motors":
            _call(t, "stop motors")
        case "drive":
            speed = t.value(v[0])
            _call(t, "drive", _times(t, speed, t.value(v[1])), _times(t, speed, t.value(v[2])))
        case "drive towards":
            _call(t, "drive towards", _number(t, v[0]))
        case "move":
            _call(t, "start move", _times(t, t.value(v[0]), t.value(v[2])), _number(t, v[1]))
            _until_done(t)
        case "turn":
            _call(t, "start turn", _times(t, t.value(v[0]), t.value(v[1])))
            _until_done(t)
        case "hand":
            _call(t, "start hand", *(_number(t, value) for value in v))
            _until_done(t)
        case "joint":
            _call(t, "start joint", t.value(v[0]), _number(t, v[1]))
            _until_done(t)
        case "level":
            _call(t, "level")
        case "read distance":
            t.store(sentence.name, _call(t, "reading", Constant(Kind.WHOLE, READING["distance"])))
        case "find":
            _call(t, "find", Constant(Kind.WHOLE, sentence.colour))
        case "follow":
            _call(t, "follow")
        case "follow for":
            _call(t, "start follow", _number(t, v[0]))
            _until_done(t)
        case "every":
            _call(t, "every", _number(t, v[0]))
            _watch_checks(t)
        case "watch":
            t.robot_watchers = [*getattr(t, "robot_watchers", []), sentence]
            only = t.robot_watchers
            t.robot_watchers = [sentence]
            try:
                _watch_checks(t)  # (checked where it is written, too)
            finally:
                t.robot_watchers = only


def value(t, expr):
    from ..checker.robotics import simulator_only
    if t.target == "arduino" and simulator_only(expr):
        raise AlankarError(f"'{expr.line.text_at(expr.span)}' is only known in the simulator.", at=expr.line,
                           why="A real robot can't know exactly where it is: 'the robot's x' is its best guess.",
                           fix="Put it inside 'if building for windows:', or use 'the robot's x' and the rest.",
                           span=expr.span)
    if expr.op == "reading":
        answer = _call(t, "reading", Constant(Kind.WHOLE, expr.values[0].value))
        if expr.kind is Kind.WHOLE:
            whole = t.temporary(Kind.WHOLE)
            t.out.append(ins.WholeOf(whole, answer, "%g isn't a whole number."))
            return whole
        return answer
    return _call(t, expr.op)

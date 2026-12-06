"""Translating the time and scheduling pillar (alankar/bridges/scheduling).

Values and sentences are each one call into the bridge. Schedules are three things:

  at the start, for a program with schedules kept in Task Scheduler: if Task Scheduler started it for one of them
  (alk_tm_scheduled_run gives its number), only that one's steps run, and the program ends;

  where each schedule is written: one kept in Task Scheduler is made (again) there, and what was done is shown; one
  the program runs itself is added to the bridge's clock (alk_tm_add), in order;

  after the program's other steps: wait for the next one due (alk_tm_next gives its number, or 0 when none is left)
  and run its steps, again and again."""

from __future__ import annotations

from ..bridges.scheduling.pillar import OPERATIONS, SCHEDULE_KINDS
from ..kinds import Kind
from . import instructions as ins
from .instructions import Constant, NamedValue


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a calendar that isn't there, a time of day that isn't one, Task Scheduler refusing
    return target


def value(translator, expr):
    return call(translator, expr.op, [translator.value(v) for v in expr.values])


def step(translator, sentence) -> None:
    said = call(translator, sentence.op, [translator.value(v) for v in sentence.values])
    if said is not None:  # cancel this program's schedules: what was removed
        translator.out.append(ins.ShowValue(said))


def save(translator, values) -> None:
    call(translator, "calendar save", [translator.value(v) for v in values])


def _whole(translator, operand):
    """A number given as a decimal (in 1.5 hours), as whole milliseconds."""
    if operand.kind is Kind.DECIMAL:
        whole = translator.temporary(Kind.WHOLE)
        translator.out.append(ins.WholeOf(whole, operand, "%g isn't a time the program can wait."))
        return whole
    return operand


def _given(translator, schedule) -> list:
    """What the bridge is given for a schedule: kind, a, b, minute of the day."""
    values = schedule.values
    kind = Constant(Kind.WHOLE, SCHEDULE_KINDS[schedule.kind])
    nothing = Constant(Kind.WHOLE, 0)
    match schedule.kind:
        case "once in":  # in 10 minutes: milliseconds
            amount, unit = values
            if amount.kind is Kind.DECIMAL:
                ms = translator.calculate("times", translator.value(amount), Constant(Kind.DECIMAL, float(unit.value)),
                                          Kind.DECIMAL)
                return [kind, _whole(translator, ms), nothing, nothing]
            ms = translator.calculate("times", translator.value(amount), Constant(Kind.WHOLE, unit.value), Kind.WHOLE)
            return [kind, ms, nothing, nothing]
        case "daily":
            return [kind, nothing, nothing, translator.value(values[0])]
        case "weekly" | "monthly nth":
            return [kind, *[translator.value(v) for v in values[:-1]], *([nothing] if schedule.kind == "weekly" else []),
                    translator.value(values[-1])]
        case "monthly day":
            return [kind, translator.value(values[0]), nothing, translator.value(values[1])]
        case _:  # once on: the day
            return [kind, translator.value(values[0]), nothing, translator.value(values[1])]


def where_written(translator, schedule) -> None:
    given = _given(translator, schedule)
    if schedule.lasting:
        said = call(translator, "keep", [Constant(Kind.WHOLE, schedule.number), *given])
        translator.out.append(ins.ShowValue(said))
    else:
        call(translator, "add", given)


def scheduled_run(translator, schedules) -> None:
    """At the start: started by Task Scheduler for schedule N, run only its steps, and end."""
    lasting = [s for s in schedules if s.lasting]
    if not lasting:
        return
    number = call(translator, "scheduled run", [])  # (a temporary: the program's names aren't made yet)
    normal = translator.label()
    translator._go_if(number, 0, normal)
    for schedule in lasting:
        steps, after = translator.label(), translator.label()
        same = translator.temporary(Kind.YES_NO)
        translator.out.append(ins.Compare(same, "is", number,
                                          Constant(Kind.WHOLE, schedule.number)))
        translator.out.append(ins.Branch(same, steps, after))
        translator.out.append(ins.Label(steps))
        translator.call(schedule.call.call)
        translator.out.append(ins.ExitProgram(Constant(Kind.WHOLE, 0)))
        translator.out.append(ins.Label(after))
    translator.out.append(ins.ExitProgram(Constant(Kind.WHOLE, 0)))  # (a number no schedule has any more)
    translator.out.append(ins.Label(normal))


def keep_done(translator, schedules) -> None:
    """After the program's other steps: schedules kept in Task Scheduler that the program no longer has are removed."""
    lasting = [s for s in schedules if s.lasting]
    if lasting:
        call(translator, "keep done", [Constant(Kind.WHOLE, len(lasting))])


def loop(translator, schedules) -> None:
    """After the program's other steps: the steps of each schedule when it is due, until none is left."""
    own = [s for s in schedules if not s.lasting]
    timers = translator.board_handlers if translator.target in ("windows", "linux") and translator.board_handlers and all(
        h.event == "every" for h in translator.board_handlers) else []
    for handler in timers:  # 'every 2 seconds:' (the boards' timer), on Windows and Linux: added to the clock after the others
        ms = _whole(translator, translator.value(handler.value))
        call(translator, "add", [Constant(Kind.WHOLE, SCHEDULE_KINDS["every"]), ms, Constant(Kind.WHOLE, 0),
                                 Constant(Kind.WHOLE, 0)])
    if own or timers:
        _dispatch(translator, [s.body for s in own] + [h.body for h in timers])


def _dispatch(translator, bodies) -> None:
    """Wait for the next due (its number, from 1, in the order they were added), run its steps, and again; until
    none is left."""
    number = translator.hidden_name("due")
    top, done = translator.label(), translator.label()
    translator.out.append(ins.Label(top))
    translator.out.append(ins.StoreName(number, call(translator, "next", [])))
    translator._go_if(NamedValue(number, Kind.WHOLE), 0, done)
    for index, body in enumerate(bodies, start=1):
        steps, after = translator.label(), translator.label()
        same = translator.temporary(Kind.YES_NO)
        translator.out.append(ins.Compare(same, "is", NamedValue(number, Kind.WHOLE), Constant(Kind.WHOLE, index)))
        translator.out.append(ins.Branch(same, steps, after))
        translator.out.append(ins.Label(steps))
        translator.steps(body)
        translator.out.append(ins.Jump(top))
        translator.out.append(ins.Label(after))
    translator.out.append(ins.Jump(top))
    translator.out.append(ins.Label(done))

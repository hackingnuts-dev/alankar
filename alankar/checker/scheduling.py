"""Checking the time and scheduling pillar's values, blocks and sentences (alankar/bridges/scheduling/pillar.py).

A schedule ('every day at 9am:') is written at the left edge, and its steps run after the program's other steps, so
they are checked after them, starting from the names certain to have a value by then (as a board's 'every 2
seconds:' is). A schedule kept in Task Scheduler (', even after a restart') runs without the program's other steps:
its steps are a sentence of their own, made here before the program is checked, so they have only their own names;
and they run with no window, so they can't show text or ask anything: they show a notification instead."""

from __future__ import annotations

from ..bridges.scheduling.pillar import APPOINTMENTS, OPERATIONS
from ..errors import AlankarError
from ..kinds import Kind

LASTING = ", even after a restart"
NUMBERS = (Kind.WHOLE, Kind.DECIMAL)


def _a(kind) -> str:
    from .checker import a
    if kind == APPOINTMENTS:
        return "a list of appointments"
    return a(kind)


def check_values(checker, op: str, values: list, line) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given == wanted or (wanted is Kind.TEXT and given is Kind.NOTHING):
            continue
        written = line.text_at(value.span) if value.span else "this"
        if op == "time of day":
            raise AlankarError(f"A time of day is written like 9am, 9:30pm, 21:30 or noon, or is text holding one, "
                               f"but '{written}' is {_a(given)}.", at=line,
                               fix="Write the time itself, or a name holding text such as \"9:30pm\".", span=value.span)
        extra = " (minutes, hours and days are whole numbers: 'for 90 minutes')" if op == "appointment" and \
            wanted is Kind.WHOLE and given is Kind.DECIMAL else ""
        raise AlankarError(f"'{operation.words}' needs {_a(wanted)} here{extra}, but '{written}' is {_a(given)}.",
                           at=line, fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    check_values(checker, step.op, step.values, step.line)


# --- schedules ----------------------------------------------------------------------------------------------------

def prepare(program) -> None:
    """Before checking: number each schedule, and make the steps of each kept in Task Scheduler a sentence of their
    own (once: checking may read the program again)."""
    from ..reader.scheduling import lasting_teach
    from ..reader.tree import Call, CallSentence, Schedule
    lasting = 0
    for sentence in list(program.sentences):
        if not isinstance(sentence, Schedule) or not sentence.lasting:
            continue
        lasting += 1
        sentence.number = lasting
        if sentence.teach is None:
            sentence.teach = lasting_teach(sentence, lasting)
            sentence.body = []
            program.sentences.append(sentence.teach)
            sentence.call = CallSentence(sentence.line, Call(sentence.line, sentence.teach.name, None,
                                                             span=sentence.line.tokens[0].span))


def find(checker, sentences: list, top: bool = True) -> None:
    """Every schedule, before the steps are checked: they are written at the left edge."""
    from ..reader.tree import Schedule
    if top:
        checker.schedules = []
    for sentence in sentences:
        if isinstance(sentence, Schedule):
            if not top or sentence.line.file:
                checker._found.append(AlankarError(
                    "Steps that run at set times are written at the left edge of the program.", at=sentence.line,
                    why="They run after the program's other steps, at their times." if not sentence.line.file
                    else "A file the program uses only teaches sentences and fixes values.",
                    fix="Move it to the left edge of the program, outside other steps."))
                continue
            checker.schedules.append(sentence)
            continue
        for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
            find(checker, inner, top=False)


def _time(checker, value, line) -> None:
    from ..reader.tree import TimeValue
    if isinstance(value, TimeValue):
        checker.kind_of(value)


def check_schedule(checker, schedule) -> None:
    """Where it is written: its times (its steps come after the program's others; see check_after)."""
    line, values = schedule.line, schedule.values
    for value in values:  # (the numbers worked out when it was read too: the minute of the day, the weekdays)
        checker.kind_of(value)
    match schedule.kind:
        case "daily" | "weekly" | "monthly nth" | "monthly day":
            _time(checker, values[-1], line)
        case "once on":
            kind = checker.kind_of(values[0])
            if kind is not Kind.DATE:
                written = line.text_at(values[0].span) if values[0].span else "this"
                raise AlankarError(f"'on ... at' needs a date, but '{written}' is {_a(kind)}.", at=line,
                                   fix="For example 'on 25 December 2026 at 8am:', or 'on today plus 1 day at 9am:'.",
                                   span=values[0].span)
            _time(checker, values[1], line)
        case "once in":
            kind = checker.kind_of(values[0])
            if kind not in NUMBERS:
                written = line.text_at(values[0].span) if values[0].span else "this"
                raise AlankarError(f"'in ... minutes' needs a number, but '{written}' is {_a(kind)}.", at=line,
                                   fix="For example 'in 10 minutes:'.", span=values[0].span)
            from ..reader.tree import NumberLiteral
            if isinstance(values[0], NumberLiteral) and values[0].value <= 0:
                raise AlankarError("'in ...' needs a time longer than none.", at=line, fix="For example 'in 10 "
                                   "minutes:'.", span=values[0].span)
    if schedule.lasting:
        checker.check_steps([schedule.call])
        _no_window(schedule.teach.body)


def _no_window(steps) -> None:
    """Steps run from Task Scheduler have no window: nothing can be shown or asked."""
    from .checker import _every_node
    from ..reader.tree import Ask, Show
    for node in _every_node(steps):
        if isinstance(node, (Show, Ask)):
            what = "show text" if isinstance(node, Show) else "ask anything"
            raise AlankarError(f"Steps that happen even after a restart can't {what}.", at=node.line,
                               why="Task Scheduler runs them with no window, often while nobody is looking.",
                               fix="Use 'show a notification ...' to tell the person something, or write to a file.")


def check_after(checker) -> None:
    """Each schedule's steps run after the program's other steps, as often as it is due: so they start from the names
    certain to have a value when those steps are done."""
    in_program = [s for s in checker.schedules if not s.lasting]
    if in_program and (checker.all_controls or checker.web_handlers or checker.game_handlers or
                       checker.live_handlers):
        first = in_program[0]
        what = "a window" if checker.all_controls else "a game" if checker.game_handlers else \
            "a website" if checker.web_handlers else "live connections"
        checker._found.append(AlankarError(
            f"Steps that run at set times can't be in a program with {what} yet.", at=first.line,
            why="The program would have to wait for both at once.",
            fix="Put the schedule in a program of its own, or add ', even after a restart' so Task Scheduler runs "
                "it."))
        return
    for schedule in in_program:
        before, start = set(checker.given), set(checker.something)
        try:
            checker.check_steps(schedule.body)
        except AlankarError as mistake:
            checker._found.append(mistake)
        checker.given, checker.something = before, start & checker.something


def outer_name(checker, ref) -> AlankarError | None:
    """'x' used in steps kept in Task Scheduler, where x belongs to the program."""
    teach = checker.instances[checker._current].teach
    if not teach.name.endswith(LASTING):
        return None
    return AlankarError(
        f"'{ref.name}' belongs to the program's other steps, which don't run when Task Scheduler runs these.",
        at=ref.line, why="Steps that happen even after a restart run on their own, so they only know the names they "
                         "give a value themselves.",
        fix=f"Give '{ref.name}' a value inside these steps: keep it in a file ('write ... to the file ...') and read "
            f"it here, or write it out.", span=ref.span)


def saved(checker, step) -> bool:
    """'save diary to "diary.ics"', where diary is a list of appointments: this pillar's."""
    from ..reader.tree import TextLiteral
    if step.op not in ("save", "calendar save") or len(step.values) < 2:
        return False
    try:
        if checker.kind_of(step.values[0]) != APPOINTMENTS:
            return False
    except AlankarError:
        return False
    step.op = "calendar save"
    check_values(checker, "calendar save", step.values, step.line)
    name = step.values[1]
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(".ics"):
        raise AlankarError(f"\"{name.value}\" doesn't end with .ics.", at=step.line,
                           why="A calendar is saved as an .ics file, which Outlook, Google Calendar and phones read.",
                           fix="End the name with .ics.", span=name.span)
    return True

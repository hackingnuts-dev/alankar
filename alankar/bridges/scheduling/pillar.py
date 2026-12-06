"""The time and scheduling pillar's values, blocks and sentences, and the bridge function each becomes.

Steps at set times (each written at the left edge; they run after the program's other steps):

    every day at 9am:                           every Monday at 6pm:  (every weekday, every Saturday and Sunday)
    on the third Monday of each month at 10am:  on the 15th of each month at 9am:
    on 25 December 2026 at 8am:                 in 10 minutes:  (seconds, hours)
    every 5 seconds:                            (the boards' timer, on Windows too)
    ..., even after a restart:                  kept in Windows Task Scheduler (alankar schedules lists them)

Values and sentences:

    the third Monday of the month of d          a date (first ... fifth, last)
    the appointments in the calendar "a.ics"    a list of appointments ('from d1 to d2': repeats worked out)
    an appointment "Dentist" on d at 9:30am for 1 hour     (an appointment's fields: name, day, starts, ends,
                                                last day, place, notes, repeats)
    save diary to "diary.ics"                   a list of appointments, as a calendar
    show a notification "Time for a walk"       (titled "Reminder")
    cancel this program's schedules

A program runs its schedules (those without ', even after a restart') itself: after its other steps it waits for the
first due, runs its steps, and waits again, until none is left ('in ...' and 'on <date>' happen once). Schedules kept in
Task Scheduler are made (again) each time the program runs normally; when Task Scheduler starts the program for one,
only that one's steps run, with no window.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, RecordKind

APPOINTMENT = RecordKind("appointment", (("name", Kind.TEXT), ("day", Kind.DATE), ("starts", Kind.TEXT),
                                         ("ends", Kind.TEXT), ("last day", Kind.DATE), ("place", Kind.TEXT),
                                         ("notes", Kind.TEXT), ("repeats", Kind.TEXT)))
APPOINTMENTS = ListKind(APPOINTMENT)
RECORDS = (APPOINTMENT,)

# How each kind of schedule is given to the bridge (alk_tm_add, alk_tm_keep): its number.
SCHEDULE_KINDS = {"every": 1, "daily": 2, "weekly": 3, "monthly nth": 4, "monthly day": 5, "once in": 6,
                  "once on": 7}


@dataclass(frozen=True)
class Operation:
    symbol: str      # the bridge's function
    takes: tuple     # the kind of each value it is given
    gives: object    # the kind of its answer (None: it gives nothing back)
    words: str       # how it is written, for messages


OPERATIONS = {
    "time of day": Operation("alk_tm_time_of_day", (Kind.TEXT,), Kind.WHOLE, "a time of day"),
    "nth weekday": Operation("alk_tm_nth_weekday", (Kind.WHOLE, Kind.WHOLE, Kind.DATE), Kind.DATE,
                             "the ... of the month of"),
    "calendar": Operation("alk_tm_calendar_read", (Kind.TEXT, Kind.DATE, Kind.DATE, Kind.WHOLE), APPOINTMENTS,
                          "the appointments in the calendar"),
    "appointment": Operation("alk_tm_appointment", (Kind.TEXT, Kind.DATE, Kind.WHOLE, Kind.WHOLE, Kind.WHOLE,
                                                    Kind.TEXT, Kind.TEXT, Kind.TEXT), APPOINTMENT, "an appointment"),
    "calendar save": Operation("alk_tm_calendar_save", (APPOINTMENTS, Kind.TEXT), None, "save ... to"),
    "notify": Operation("alk_tm_notify", (Kind.TEXT, Kind.TEXT), None, "show a notification"),
    "cancel": Operation("alk_tm_cancel", (), Kind.TEXT, "cancel this program's schedules"),
    # (what the translator uses to run schedules)
    "add": Operation("alk_tm_add", (Kind.WHOLE, Kind.WHOLE, Kind.WHOLE, Kind.WHOLE), None, "a schedule"),
    "next": Operation("alk_tm_next", (), Kind.WHOLE, "the next schedule due"),
    "scheduled run": Operation("alk_tm_scheduled_run", (), Kind.WHOLE, "a scheduled run"),
    "keep": Operation("alk_tm_keep", (Kind.WHOLE,) * 5, Kind.TEXT, "even after a restart"),
    "keep done": Operation("alk_tm_keep_done", (Kind.WHOLE,), None, "even after a restart"),
}


def scheduling_nodes(sentences):
    """Every node of the pillar's in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, BoardEvent, Schedule, Teach, TimeStep, TimeValue
    for node in _every_node(sentences):
        if isinstance(node, (TimeValue, TimeStep, Schedule)) or (isinstance(node, AiStep) and
                                                                   node.op == "calendar save"):
            yield node
        elif isinstance(node, BoardEvent) and node.event == "every":  # (the boards' timer, on Windows)
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from scheduling_nodes(sentence.body)


def uses_scheduling(sentences) -> bool:
    return next(scheduling_nodes(sentences), None) is not None


def keeps_schedules(sentences) -> bool:
    """Does the program keep a schedule in Task Scheduler (so it needs alankar-scheduled.exe next to it)?"""
    from ...reader.tree import Schedule
    return any(isinstance(s, Schedule) and s.lasting for s in sentences)


def notifies(sentences) -> bool:
    """Does the program show a notification (on Linux: over D-Bus, so it is linked with libdbus-1)?"""
    return any(getattr(node, "op", None) == "notify" for node in scheduling_nodes(sentences))


def reads_calendars(sentences) -> bool:
    """Does the program read a calendar (on Linux: its time zones with ICU, so it is linked with libicu)?"""
    from ...reader.tree import TimeValue
    return any(isinstance(node, TimeValue) and node.op == "calendar" for node in scheduling_nodes(sentences))

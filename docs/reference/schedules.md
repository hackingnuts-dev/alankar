---
title: "Reference: Schedules and notifications"
order: 17
description: "Steps that run at set times, and notifications"
generated: true
---

# Schedules and notifications

Steps that run at set times, and notifications.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [scheduling](#scheduling), [notification](#notification), [cancelling](#cancelling).

## scheduling

Steps that run at set times (the time and scheduling pillar), after the program's other steps, for as long as it runs: every day, on days of the week ("every Monday", "every weekday", "every Saturday and Sunday"), on a weekday of each month ("on the third Monday of each month", first to fourth, or last), on a day of each month ("on the 15th of each month"), once on a date, or once after a while ("in 10 minutes", seconds, hours). A time of day is written 9am, 9:30pm, 21:30, noon or midnight, or is a value holding text like that. They follow this computer's clock: one missed while it was asleep happens when it wakes. ", even after a restart" keeps the schedule in Windows Task Scheduler, so it happens even when the program isn't running, until it is removed ("alankar schedules" lists them, "alankar schedules remove" removes them): those steps run on their own, with no window, so they use only names they give a value themselves, and show a notification rather than text. Written at the left edge.

Examples:

```alankar fragment
every day at 9am:
every Monday at 6pm:
on the third Monday of each month at 10am:
in 10 minutes:
every day at 9am, even after a restart:
```

Every way to write it (the first is the usual one):

- `every day at {value}, even after a restart:`
- `every day at {value}:`
- `on the {value} of each month at {value}, even after a restart:`
- `on the {value} of each month at {value}:`
- `every {value} at {value}, even after a restart:`
- `every {value} at {value}:`
- `on {value} at {value}, even after a restart:`
- `on {value} at {value}:`
- `in {value} seconds, even after a restart:`
- `in {value} minutes, even after a restart:`
- `in {value} hours, even after a restart:`
- `in {value} second, even after a restart:`
- `in {value} minute, even after a restart:`
- `in {value} hour, even after a restart:`
- `in {value} milliseconds:`
- `in {value} millisecond:`
- `in {value} seconds:`
- `in {value} minutes:`
- `in {value} hours:`
- `in {value} second:`
- `in {value} minute:`
- `in {value} hour:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## notification

Shows a notification from Windows, in the corner of the screen and in its list of notifications, titled with the program's name (or "titled ..."). A program waits for it to be seen, or half a minute at most, before it ends.

Examples:

```alankar fragment
show a notification "Time for a walk"
show a notification "Drink some water" titled "Reminder"
```

Every way to write it (the first is the usual one):

- `show a notification {value} titled {value}`
- `show a notification {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## cancelling

Removes every schedule this program keeps in Windows Task Scheduler (", even after a restart"), and says how many.

Examples:

```alankar fragment
cancel this program's schedules
```

Every way to write it (the first is the usual one):

- `cancel this program's schedules`

# Time and scheduling: what Alankar puts on the computer

Everything in this pillar is part of Windows: the clock, notifications, Task Scheduler, and ICU (the time-zone
library Windows ships in `icu.dll`). Nothing is downloaded and nothing is redistributed, so there are no licences to
record. Nothing needs an administrator.

## Schedules a program runs itself

`every day at 9am:`, `in 10 minutes:` and the other schedules without `, even after a restart` run inside the
program, after its other steps, for as long as it is open. They leave nothing behind. If the computer sleeps through
one, it happens when the computer wakes. A program that is closed misses them.

## Schedules kept in Windows Task Scheduler

`, even after a restart` keeps a schedule in Windows Task Scheduler instead:

- Each one is a task in the user's own folder `\Alankar`, named after the program and its number in the program:
  `\Alankar\daily_reminder 1`. Its description says when it happens, which program it runs, and the command that
  removes it.
- It runs as the user who ran the program, only while they are signed in (no password is stored), with no window.
  It is limited to an hour, never runs twice at once, and runs as soon as it can if the computer was off at the
  time.
- It starts `alankar-scheduled.exe` next to the program, which starts the program with `--alankar-scheduled N`. Then
  only schedule N's steps run, and the program ends.
- A program makes its schedules again each time it runs normally, so a changed time replaces the old one. A schedule
  the program no longer has is removed then too.
- A once-only schedule (`on 25 December 2026 at 8am`, `in 10 minutes`) is removed by Task Scheduler a week after it
  has run.

Seeing and removing them:

```
alankar schedules                         every one, when it next happens, how its last run ended, and whether
                                          its program is still there
alankar schedules remove daily_reminder   every one of that program's
alankar schedules remove --all            every one
```

A program can remove its own with `cancel this program's schedules`. They can also be seen and removed in Task
Scheduler itself (Task Scheduler Library, Alankar). `alankar doctor` lists any whose program has been moved or
deleted.

## Calendars

`.ics` files (iCalendar, RFC 5545) are read and written by Alankar's own C. Times written in another time zone, by
its IANA name or by Outlook's Windows name, or in UTC, are moved into this computer's time zone with ICU. A calendar
Alankar writes has "floating" times, which every calendar program shows as written. Repeats can be every N days,
weeks, months or years, on given weekdays, on the nth or last weekday of a month, or on given days of the month or
months, up to a count or a date. Days left out (EXDATE), changed days (RECURRENCE-ID) and cancelled appointments
are handled. A few rare parts of a rule (BYSETPOS, BYWEEKNO, BYYEARDAY, by hour) are not worked out: such a repeat
is worked out without them, so it may give extra days. Its `repeats` ends with the rule as the calendar wrote it, and
saving the calendar again writes that rule unchanged.

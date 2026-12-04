# Daily Reminder

The time and scheduling pillar's milestone: a program, written in Alankar, that asks what to be reminded of and when,
then has Windows show that reminder as a notification every day at that time. The reminder still comes after the
computer restarts, and whether or not the program is open.

```
alankar build daily_reminder.alk
daily_reminder                    asks for the words and the time, and keeps the reminder in Windows Task Scheduler
alankar schedules                 lists it (and every other program's)
daily_reminder                    run it again to change the reminder or turn it off
alankar schedules remove daily_reminder     removes it without running the program
```

Nothing is downloaded and no administrator is needed. Windows Task Scheduler keeps the schedule in the user's own
folder `\Alankar`, as `daily_reminder 1`. At the time, it starts the program with no window; only the steps under
`every day at time, even after a restart:` run, and they show the notification.

A session (what was typed is after each question):

```
Daily Reminder

What should the reminder say? Drink some water
At what time, every day? (like 9am, 6:30pm or 21:15) 9:30pm
Every day at 21:30, even after a restart: kept in Windows Task Scheduler as "Alankar\daily_reminder 1" ('alankar schedules' lists it; 'alankar schedules remove daily_reminder' removes it).

Done. Close this window: the reminder will come anyway.
To see it: alankar schedules. To change it or turn it off, run this program again.
```

A time that isn't one (`25:00`) stops the program with a message saying how to write it, before anything is saved.

How it works:

- `every day at time, even after a restart:` makes the schedule where it is written, with the time typed in.
  Running the program again makes it again, so a changed time replaces the old one.
- Its steps run on their own when Task Scheduler starts the program. They don't know the program's other names, so
  the words are kept in `reminder.txt` next to the program and read back there.
- `cancel this program's schedules` removes it ("turn it off").

`alankar-scheduled.exe` is put next to the program when it is built. It is the small program that Task Scheduler
starts, so no console window opens. Keep it next to `daily_reminder.exe`. If the program is moved or deleted,
`alankar schedules` says so and gives the command that removes the schedule.

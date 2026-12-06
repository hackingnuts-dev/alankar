---
title: "Remind me every day"
order: 12
description: "A notification at the same time every day, even after the computer restarts"
---

# Remind me every day

```alankar build-only
every day at 9am, even after a restart:
    show a notification "Time to drink some water" titled "Good morning"
```

Run it once. From then on, at 9 every morning, a notification appears in the corner of the screen, even after
the computer restarts. `alankar schedules` lists the schedules programs keep, and removes one when you ask.

Other times are written as you would say them: `every Monday at 6pm:`, `on the third Monday of each month at
10am:`, `in 10 minutes:`. See the reference's [schedules](../reference/schedules.md).

(On Windows the schedule is kept in Windows' Task Scheduler. The tests build this recipe without running it, so
they never add a schedule to the computer.)

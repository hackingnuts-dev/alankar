---
title: "Work with dates"
order: 6
description: "Days between dates, days of the week, and dates in the future"
---

# Work with dates

Dates are written as people write them, and Alankar can do maths with them:

```alankar
exam is 15 March 2027
show the day of the week of exam
show exam plus 30 days
show exam minus 2 weeks
show the number of days from 1 January 2027 to exam
show exam is after 1 March 2027
dates is a list of 2 May 2027, 1 January 2027, 20 February 2027
show dates sorted from smallest to largest
```

```output
Monday
14 April 2027
1 March 2027
73
yes
1 January 2027, 20 February 2027, 2 May 2027
```

`today` is today's date, so this counts down to a birthday:

```alankar build-only
birthday is 12 May 2027
days is the number of days from today to birthday
if days is more than 0:
    show days joined with " days until the birthday"
otherwise:
    show "The birthday has passed"
```

(The tests build this one without running it, because its answer changes every day.)

A date's parts are `the year of`, `the month of` and `the day of`:

```alankar
d is 15 August 2027
show "Year " joined with the year of d joined with ", month " joined with the month of d joined with ", day " joined with the day of d
```

```output
Year 2027, month August, day 15
```

---
title: "Call a web API"
order: 8
description: "Get data from a web address, read its JSON, and use it"
---

# Call a web API

A **web API** is a web address made for programs: it answers with data instead of a page for people. Most answer
in **JSON**, the text format programs use to share data. This recipe uses Open-Meteo's free weather forecast. The
address asks for the daily highest temperature in Delhi for the next three days, and it answers like this (spaced
out here, to be easier to read):

```page https://api.open-meteo.com/v1/forecast?latitude=28.61&longitude=77.21&daily=temperature_2m_max&forecast_days=3
{
  "latitude": 28.625,
  "longitude": 77.25,
  "timezone": "GMT",
  "daily_units": {"time": "iso8601", "temperature_2m_max": "°C"},
  "daily": {
    "time": ["2027-05-10", "2027-05-11", "2027-05-12"],
    "temperature_2m_max": [41.2, 42.6, 39.8]
  }
}
```

```alankar
address is "https://api.open-meteo.com/v1/forecast?latitude=28.61&longitude=77.21&daily=temperature_2m_max&forecast_days=3"
page is ""
try to get the page at address and call it page; if that fails:
    show "I couldn't reach the weather service. Is the internet on?"
    stop the program with code 1
forecast is the JSON in page
days is forecast's daily's time as a list of text
highs is forecast's daily's temperature_2m_max as a list of numbers
unit is forecast's daily_units's temperature_2m_max as text
for each n from 1 to the length of days:
    show item n of days joined with ": up to " joined with item n of highs joined with " " joined with unit
hottest is item 1 of (highs sorted from largest to smallest)
show "Hottest: " joined with hottest joined with " " joined with unit
```

```output
2027-05-10: up to 41.2 °C
2027-05-11: up to 42.6 °C
2027-05-12: up to 39.8 °C
Hottest: 42.6 °C
```

How it works:

- `get the page at` fetches the answer as text, inside `try`, in case there is no internet.
- `the JSON in page` reads the JSON. If the text isn't JSON, it fails, and says on which line and letter the
  mistake is.
- `forecast's daily` is the field called `daily`, and `forecast's daily's time` the field `time` inside it, just
  like a record's fields.
- `as a list of numbers` turns a JSON list into an Alankar list, so `sorted`, `the sum of` and the rest work on it. The
  others are `as text`, `as a number`, `as a whole number`, `as yes or no`, `as a list of ...` and `as a table of
  ...`. If the JSON holds something else, it fails, saying where and what is there.

(The box above shows what the address gave on one day. The tests use exactly that answer, so they run on any
computer, with or without internet; when you run it, you get today's forecast.)

**When you don't know what an answer holds,** show it: `show forecast` shows the JSON, `show the fields of
forecast` the names of its fields, and `show the kind of forecast's daily` says whether it is text, a number,
true or false, null, a list or an object. A field that may be missing or `null` is checked first:
`if forecast's daily is null:` or `if "daily" is in the fields of forecast:`.

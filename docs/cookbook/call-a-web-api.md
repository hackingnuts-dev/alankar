---
title: "Call a web API"
order: 8
description: "Get data from a web address and use it"
---

# Call a web API

A **web API** is a web address made for programs: it answers with data instead of a page for people. Many are
free. This recipe uses Open-Meteo's free weather forecast, asking it for CSV (rows of text), which is easy to take
apart. The address gives the daily highest temperature in Delhi for the next three days:

```page https://api.open-meteo.com/v1/forecast?latitude=28.61&longitude=77.21&daily=temperature_2m_max&forecast_days=3&format=csv
latitude,longitude,elevation,utc_offset_seconds,timezone,timezone_abbreviation
28.625,77.25,216.0,0,GMT,GMT

time,temperature_2m_max (°C)
2027-05-10,41.2
2027-05-11,42.6
2027-05-12,39.8
```

```alankar
address is "https://api.open-meteo.com/v1/forecast?latitude=28.61&longitude=77.21&daily=temperature_2m_max&forecast_days=3&format=csv"
forecast is ""
try to get the page at address and call it forecast; if that fails:
    show "I couldn't reach the weather service. Is the internet on?"
    stop the program with code 1
for each row in split forecast by lines:
    if row matches the pattern "####-##-##,*":
        parts is split row by commas
        show item 1 of parts joined with ": up to " joined with item 2 of parts joined with " °C"
```

```output
2027-05-10: up to 41.2 °C
2027-05-11: up to 42.6 °C
2027-05-12: up to 39.8 °C
```

How it works: `get the page at` fetches the answer as text, inside `try`, in case there is no internet. The
answer has a few lines about the place, a blank line, and then the rows; `matches the pattern "####-##-##,*"`
keeps only the rows that start with a date (`#` is any digit, `*` is anything).

(The box above shows what the address gave on one day. The tests use exactly that answer, so they run on any
computer, with or without internet; when you run it, you get today's forecast.)

Alankar can write JSON (`as JSON`) but can't read it back into values yet, so prefer an API's CSV or plain-text
answer when it offers one.

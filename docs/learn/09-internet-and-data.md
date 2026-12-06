---
title: "The internet and data"
order: 9
description: "Getting web pages and data from the internet, picking out what you need, sharing and reading JSON, and asking an AI"
---

# Lesson 9: The internet and data

Much of the world's information is a web address away: the weather, exchange rates, news, and services built for
programs to ask, called **web APIs**. In this lesson your programs get things from the internet, pick out the
parts they need, share data in a format other programs understand, and ask an AI.

A note about the examples: each shows, in a box labelled with a web address, what that address gives. The
documentation's tests use exactly that answer, so they run the same on any computer, with or without internet.
When you run them yourself, they really fetch the page, and today's answer may be different.

## Getting a page

`get the page at ... and call it ...` fetches what is at a web address, as text. Say the address gives:

```page https://wttr.in/Delhi?format=3
Delhi: ☀️ +31°C
```

Then:

```alankar
get the page at "https://wttr.in/Delhi?format=3" and call it weather
show "The weather right now: " joined with weather
```

```output
The weather right now: Delhi: ☀️ +31°C
```

(wttr.in is a free weather service; `?format=3` asks it for one short line.)

## When the internet isn't there

There may be no internet, or the site may be down. That makes `get` fail, so put it in `try to ...; if that
fails:` and say something helpful:

```alankar build-only
try to get the page at "https://wttr.in/Delhi?format=3" and call it weather; if that fails:
    weather is "unknown (I couldn't reach the weather service)"
show "Weather: " joined with weather
```

(The tests build this one without running it: its point is what happens with no internet, which a test can't
choose.)

## Picking out what you need

What comes back is text, so lesson 2's text tools and lesson 5's lists work on it. `split ... by` cuts it into
parts:

```page https://wttr.in/Delhi?format=3
Delhi: ☀️ +31°C
```

```alankar
get the page at "https://wttr.in/Delhi?format=3" and call it weather
parts is split weather by ": "
show "Place: " joined with item 1 of parts
show "Now: " joined with item 2 of parts
```

```output
Place: Delhi
Now: ☀️ +31°C
```

Many services can answer in CSV, one row a line, which splits easily. This one gives a city's temperature
forecast for the next three days:

```page https://example.com/forecast.csv
day,low,high
Monday,24,33
Tuesday,25,35
Wednesday,23,31
```

```alankar
get the page at "https://example.com/forecast.csv" and call it forecast
rows is split forecast by lines
hottest is 0
for each row in rows:
    parts is split row by commas
    if item 1 of parts is not "day":
        high is the number in item 3 of parts
        show item 1 of parts joined with ": up to " joined with high joined with "°C"
        if high is more than hottest, hottest is high
show "Hottest: " joined with hottest joined with "°C"
```

```output
Monday: up to 33°C
Tuesday: up to 35°C
Wednesday: up to 31°C
Hottest: 35°C
```

`the matches of the regular expression ... in ...` finds every piece of text of a certain shape: here, every
number:

```alankar
text is "Rooms 12, 15 and 108 are free"
show the matches of the regular expression "[0-9]+" in text
```

```output
12, 15, 108
```

## Sharing data: JSON

**JSON** is the text format programs use to share data. `as JSON` writes any value in it, ready to save in a file
or send to another program:

```alankar
student is a person with name "Asha" and age 20
show student as JSON
marks is a list of 91, 78, 85
show marks as JSON
prices is a table of "pen" to 15, "ink" to 40
show prices as JSON
write student as JSON to the file student.json
```

```output
{"name": "Asha", "age": 20}
[91, 78, 85]
{"pen": 15, "ink": 40}
```

`send ... to the page at ...` sends a value to a web address, as JSON, and gets the answer back: this is how a
program hands a booking or an order to a website.

## Reading JSON

Many web addresses made for programs (**web APIs**) answer in JSON. `the JSON in` reads JSON text, and then you
read inside it with the words you already know: `'s` for a field, `item 2 of` for an item of a list, and `for
each` to go through a list. Say this address answers with a student:

```page https://example.com/students/7
{"name": "Asha", "age": 20, "marks": [91, 78, 85], "member": true}
```

```alankar
get the page at "https://example.com/students/7" and call it page
student is the JSON in page
show student's name
for each mark in student's marks:
    show mark
```

```output
Asha
91
78
85
```

What comes out of JSON is a **JSON value**: it shows as it is, but to do maths with it, or anything else an
Alankar value does, say what it is with `as`:

| Write | To get |
| --- | --- |
| `student's name as text` | text |
| `student's age as a whole number` | a whole number |
| `student's height as a number` | a number that may have decimals |
| `student's member as yes or no` | yes or no (JSON writes them `true` and `false`) |
| `student's marks as a list of whole numbers` | a list (also `a list of numbers`, `a list of text`, ...) |
| `student's prices as a table of numbers` | a table, from each field's name to its value |

With the same answer:

```page https://example.com/students/7
{"name": "Asha", "age": 20, "marks": [91, 78, 85], "member": true}
```

```alankar
get the page at "https://example.com/students/7" and call it page
student is the JSON in page
age is student's age as a whole number
show "Next year: " joined with age plus 1
marks is student's marks as a list of whole numbers
show "Total: " joined with the sum of marks
if student's member as yes or no:
    show "A member"
```

```output
Next year: 21
Total: 254
A member
```

JSON's `null` means "nothing": `if student's phone is null:` checks for it.

## Asking an AI

`ask the AI ... and call it ...` sends a question to an AI and gives you its answer as text. It needs an
OpenRouter key in the setting `OPENROUTER_API_KEY` (see [the cookbook's AI recipe](../cookbook/use-ai.md)). Say
the AI answers:

```ai-answer
A haiku about rain:
Soft rain on the roof,
the garden drinks quietly,
puddles hold the sky.
```

```alankar
try to ask the AI "Write a haiku about rain" and call it poem; if that fails:
    poem is "(the AI couldn't answer just now)"
show poem
```

```output
A haiku about rain:
Soft rain on the roof,
the garden drinks quietly,
puddles hold the sky.
```

An AI's answer is different every time, so a program should use it as text to show, not as something to check
exactly.

## Making a website

A program can be a website too. `serve a website on port 8000` starts one, and `when someone asks for ...:` says
how to answer each address:

```alankar build-only
serve a website on port 8000

when someone asks for /:
    reply with "<h1>Hello from Alankar</h1><p>Try <a href='/time'>the time</a>.</p>"

when someone asks for /time:
    reply with "It is " joined with the time now
```

Run it, then open `http://localhost:8000` in your browser. (The tests build it without running it, since a
website runs until it is stopped.)

## Common mistakes

**Leaving out a word.** The sentence is `get the page at ...`:

```alankar mistake
get the page "https://example.com" and call it page
```

```error
Line 1: 'get the page "https://example.com" and call it page'. I don't recognise this 'get' sentence. A sentence starting with 'get' is written like this: 'get the page at ... and call it a name'; 'get the page at ...'. Check the words after it, and their order.
```

**Doing maths with text from a page.** A page is text; use `the number in` first:

```page https://example.com/count.txt
41
```

```alankar mistake
get the page at "https://example.com/count.txt" and call it count
show count plus 1
```

```error
Line 2: 'show count plus 1'. I can't do maths with text. 'count' is text, and 'plus' needs numbers. Use a number here. If 'count' holds a number written as text, turn it into a number with 'the number in count'. To put text together, use 'joined with', for example: show "Hello, " joined with name.
```

**Asking JSON for a field it doesn't have.** The program stops and lists the fields there are:

```page https://example.com/students/7
{"name": "Asha", "age": 20}
```

```alankar mistake
get the page at "https://example.com/students/7" and call it page
student is the JSON in page
show student's nmae
```

```error
Line 3: 'show student's nmae'. The JSON object has no field "nmae". Its fields are: name, age.
```

**Reading text that isn't JSON.** The message says on which line and at which letter the mistake is. Here a
comma is missing after `"Asha"`:

```page https://example.com/students/8
{"name": "Asha" "age": 20}
```

```alankar mistake
get the page at "https://example.com/students/8" and call it page
student is the JSON in page
```

```error
Line 2: 'student is the JSON in page'. This isn't JSON: on line 1, at letter 17, a field of an object is followed by a comma, or by } at the end of the object, but there is '"age": 20}'.
```

## Exercises

1. The address `https://example.com/quote.txt` gives a quote and its author, separated by ` - `. Get it, and
   show the quote and the author on separate lines.
2. Make a list of three records for books (title and pages) and show the list as JSON.
3. The address `https://example.com/prices` answers `{"pen": 15, "ink": 40, "paper": 120}`. Get it, and show
   the total of the prices.

## Answers

**1.**

```page https://example.com/quote.txt
Simplicity is the soul of efficiency - Austin Freeman
```

```alankar
get the page at "https://example.com/quote.txt" and call it line
parts is split line by " - "
show item 1 of parts
show "said " joined with item 2 of parts
```

```output
Simplicity is the soul of efficiency
said Austin Freeman
```

**2.**

```alankar
books is a list of (a book with title "Rivers" and pages 310), (a book with title "Small Stories" and pages 120), (a book with title "Maps" and pages 96)
show books as JSON
```

```output
[{"title": "Rivers", "pages": 310}, {"title": "Small Stories", "pages": 120}, {"title": "Maps", "pages": 96}]
```

**3.** An object becomes a table with `as a table of ...`, and `the values of` a table is a list:

```page https://example.com/prices
{"pen": 15, "ink": 40, "paper": 120}
```

```alankar
get the page at "https://example.com/prices" and call it page
prices is the JSON in page as a table of whole numbers
show "Total: " joined with the sum of (the values of prices)
```

```output
Total: 175
```

Next: [Lesson 10: Putting it together](10-putting-it-together.md).

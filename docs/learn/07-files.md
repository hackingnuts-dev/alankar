---
title: "Files"
order: 7
description: "Saving to files and reading them back, line by line, so a program remembers things after it ends"
---

# Lesson 7: Files

When a program ends, its names and values are gone. To keep something for next time (a high score, a to-do
list, the day's sales), the program saves it in a **file**. In this lesson your programs write files and read
them back.

The files go in the folder the program runs in, unless you give a folder too.

## Writing and reading

`write ... to the file` saves a value in a file. `read the file ... and call it ...` reads the whole file back as
text:

```alankar
write "Buy milk" to the file todo.txt
read the file todo.txt and call it saved
show saved
```

```output
Buy milk
```

`write` replaces whatever the file held before. To keep what is there and add a line at the end, use
`add ... to the end of the file`:

```alankar
write "Buy milk" to the file todo.txt
add "Call grandma" to the end of the file todo.txt
add "Water the plants" to the end of the file todo.txt
read the file todo.txt and call it saved
show saved
```

```output
Buy milk
Call grandma
Water the plants
```

## Going through a file line by line

`split ... by lines` turns the text into a list of lines, ready for `for each`:

```alankar
write "Asha" to the file names.txt
add "Ravi" to the end of the file names.txt
add "Dev" to the end of the file names.txt
read the file names.txt and call it text
number is 1
for each name in split text by lines:
    show number joined with ". " joined with name
    add 1 to number
```

```output
1. Asha
2. Ravi
3. Dev
```

## Numbers in files

A file holds text. To do maths with a number read from a file, turn the text back into a number with
`the number in`:

```alankar
write 41 to the file score.txt
read the file score.txt and call it saved
score is the number in saved
add 1 to score
show "Score: " joined with score
```

```output
Score: 42
```

## Reading a file that may not be there

The first time a program runs, its file may not exist yet. Check with `the file ... exists`, or try to read it
and say what to do if that fails:

```alankar
if the file visits.txt exists:
    read the file visits.txt and call it saved
    visits is the number in saved
otherwise:
    visits is 0
add 1 to visits
write visits to the file visits.txt
show "This program has been run " joined with visits joined with " time(s)"
```

```output
This program has been run 1 time(s)
```

Run it again and it counts 2, then 3: it remembers.

```alankar
try to read the file settings.txt and call it settings; if that fails:
    show "No settings yet, so I'll use the usual ones."
show "Carrying on"
```

```output
No settings yet, so I'll use the usual ones.
Carrying on
```

## A file of rows: CSV

A CSV file (comma-separated values) is a table in text: one row a line, with commas between the parts.
Spreadsheets can save and open them. Say the file `sales.csv` holds:

```file sales.csv
Monday,120
Tuesday,95
Wednesday,140
```

Then this adds up the sales:

```alankar
read the file sales.csv and call it text
total is 0
for each row in split text by lines:
    parts is split row by commas
    day is item 1 of parts
    amount is the number in item 2 of parts
    show day joined with ": " joined with amount
    add amount to total
show "Total: " joined with total
```

```output
Monday: 120
Tuesday: 95
Wednesday: 140
Total: 355
```

## Folders

`make the folder` makes a folder (nothing happens if it is there already), and a file name can start with the
folder it is in:

```alankar
make the folder "reports"
write "All good" to the file "reports/today.txt"
show the file "reports/today.txt" exists
```

```output
yes
```

## Common mistakes

**Reading a file that isn't there.** Without `try` or a check, the program stops and says which file:

```alankar mistake
read the file missing.txt and call it text
show text
```

```error
Line 1: 'read the file missing.txt and call it text'. I couldn't read the file missing.txt: it doesn't exist, or can't be opened.
```

**Doing maths with text from a file.** What is read is text, even when it looks like a number:

```alankar mistake
write 41 to the file score.txt
read the file score.txt and call it saved
show saved plus 1
```

```error
Line 3: 'show saved plus 1'. I can't do maths with text. 'saved' is text, and 'plus' needs numbers. Use a number here. If 'saved' holds a number written as text, turn it into a number with 'the number in saved'. To put text together, use 'joined with', for example: show "Hello, " joined with name.
```

## Exercises

1. Write three of your favourite colours to `colours.txt`, one per line, then read the file and show each colour
   in capitals.
2. Keep a list of scores in `scores.txt`: add three scores to the end of it, then read them back and show their
   total.
3. The file `prices.csv` holds lines such as `pen,15`. Read it and show the most expensive item's name.

## Answers

**1.**

```alankar
write "red" to the file colours.txt
add "green" to the end of the file colours.txt
add "blue" to the end of the file colours.txt
read the file colours.txt and call it text
for each colour in split text by lines:
    show colour in capitals
```

```output
RED
GREEN
BLUE
```

**2.**

```alankar
write 12 to the file scores.txt
add 30 to the end of the file scores.txt
add 8 to the end of the file scores.txt
read the file scores.txt and call it text
total is 0
for each line in split text by lines:
    add the number in line to total
show "Total: " joined with total
```

```output
Total: 50
```

**3.** With this `prices.csv`:

```file prices.csv
pen,15
book,120
ink,40
```

```alankar
read the file prices.csv and call it text
dearest is ""
highest is 0
for each row in split text by lines:
    parts is split row by commas
    price is the number in item 2 of parts
    if price is more than highest:
        highest is price
        dearest is item 1 of parts
show dearest
```

```output
book
```

Next: [Lesson 8: Windows and buttons](08-windows-and-buttons.md).

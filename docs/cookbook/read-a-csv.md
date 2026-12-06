---
title: "Read a CSV file"
order: 1
description: "Read rows from a spreadsheet file (CSV) and add up a column"
---

# Read a CSV file

A CSV file is a table saved as text: one row a line, with commas between the columns. Spreadsheets (Excel, Google
Sheets, LibreOffice) can save one: choose "CSV" when you save.

Say `marks.csv` holds:

```file marks.csv
name,maths,science
Asha,91,84
Ravi,67,72
Dev,78,95
```

This reads it, skips the first row (the column names), and shows each pupil's total and the class average:

```alankar
read the file marks.csv and call it text
rows is split text by lines
totals is an empty list
for each row in rows:
    parts is split row by commas
    if item 1 of parts is not "name":
        total is the number in item 2 of parts plus the number in item 3 of parts
        show item 1 of parts joined with ": " joined with total
        add total to the end of totals
show "Class average: " joined with the average of totals with 1 decimal place
```

```output
Asha: 175
Ravi: 139
Dev: 173
Class average: 162.3
```

How it works: `split text by lines` gives one item per row, and `split row by commas` gives one item per column.
What is read is text, so `the number in` turns it into a number before adding.

If the file might not be there, see [lesson 7](../learn/07-files.md#reading-a-file-that-may-not-be-there).

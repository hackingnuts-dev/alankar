---
title: "Write a CSV file"
order: 2
description: "Save a list of records as a spreadsheet file (CSV)"
---

# Write a CSV file

To save data a spreadsheet can open, write the column names on the first line, then one line for each record,
with commas between the values:

```alankar
products is a list of (a product with name "Pen" and price 15 and stock 120), (a product with name "Notebook" and price 60 and stock 45), (a product with name "Ink" and price 40 and stock 30)
write "name,price,stock" to the file products.csv
for each product in products:
    add product's name joined with "," joined with product's price joined with "," joined with product's stock to the end of the file products.csv
read the file products.csv and call it saved
show saved
```

```output
name,price,stock
Pen,15,120
Notebook,60,45
Ink,40,30
```

`write` starts the file afresh with the column names; each `add ... to the end of the file` adds one row. Open
`products.csv` in a spreadsheet, and each value is in its own column.

A value with a comma in it (such as `"Pens, blue"`) would split into two columns; choose another separator, such
as a semicolon, or leave commas out of the values.

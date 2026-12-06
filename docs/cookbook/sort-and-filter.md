---
title: "Sort and filter a list"
order: 4
description: "Pick out the items you want, in the order you want"
---

# Sort and filter a list

`every ... that ...` (or `whose`, for records) picks items, and `sorted` puts them in order. They work on lists of
numbers, text and records:

```alankar
scores is a list of 45, 92, 67, 88, 30
show every score in scores that is at least 50
show scores sorted from largest to smallest
show item 1 of (scores sorted from largest to smallest)

people is a list of (a person with name "Ravi" and age 34), (a person with name "Asha" and age 19), (a person with name "Dev" and age 52)
for each person in every person in people whose age is more than 30, sorted by name:
    show person's name joined with ", " joined with person's age
```

```output
92, 67, 88
92, 88, 67, 45, 30
92
Dev, 52
Ravi, 34
```

`a list of ... for each ... in ...` makes a new list from another, worked out item by item:

```alankar
prices is a list of 100, 250, 40
with_tax is a list of price times 1.18 for each price in prices
show with_tax
names is a list of "asha", "ravi"
show a list of name in capitals for each name in names
```

```output
118, 295, 47.2
ASHA, RAVI
```

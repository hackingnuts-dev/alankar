---
title: "Lists and tables"
order: 5
description: "Keeping many values together: lists, tables that look things up, and records with several parts"
---

# Lesson 5: Lists and tables

One name, one value has been enough so far. But a class has thirty marks, and a shop has hundreds of prices.
This lesson shows three ways to keep many values together: **lists**, **tables** and **records**.

## Lists

A list keeps values in order. `a list of` makes one:

```alankar
scores is a list of 70, 85, 90
show scores
show the length of scores
show item 1 of scores
show item 3 of scores
```

```output
70, 85, 90
3
70
90
```

Items are counted from 1: `item 1` is the first.

`for each` goes through a list, giving each item a name in turn:

```alankar
scores is a list of 70, 85, 90
total is 0
for each score in scores:
    add score to total
show "Total: " joined with total
show "Average: " joined with total divided by the length of scores with 1 decimal place
```

```output
Total: 245
Average: 81.7
```

Alankar can also add them up and average them for you: `the sum of scores` and `the average of scores`.

## Growing a list

A list can start empty and grow. `add ... to the end of` puts an item on the end:

```alankar
squares is an empty list
for each n from 1 to 5:
    add n times n to the end of squares
show squares
```

```output
1, 4, 9, 16, 25
```

`remove` takes an item out again, and `is in` checks whether an item is there:

```alankar
fruits is a list of "apple", "banana", "cherry"
remove "banana" from fruits
show fruits
show "apple" is in fruits
show "banana" is in fruits
```

```output
apple, cherry
yes
no
```

## Choosing and sorting

`every ... that ...` picks the items that match a condition, and `sorted` puts a list in order:

```alankar
numbers is a list of 12, 5, 30, 8, 21
show every number in numbers that is more than 10
show numbers sorted from smallest to largest
show numbers sorted from largest to smallest
names is a list of "Ravi", "Asha", "Dev"
show names sorted
```

```output
12, 30, 21
5, 8, 12, 21, 30
30, 21, 12, 8, 5
Asha, Dev, Ravi
```

## Tables

A **table** looks things up: each value is filed under a **key**. `a table of` makes one, with `to` between each
key and its value:

```alankar
prices is a table of "pen" to 15, "book" to 120, "ink" to 40
show prices for "book"
prices for "eraser" is 5
set prices for "pen" to 20
show prices
for each thing in prices:
    show thing joined with " costs " joined with prices for thing
```

```output
120
pen: 20, book: 120, ink: 40, eraser: 5
pen costs 20
book costs 120
ink costs 40
eraser costs 5
```

`count each` makes a table for you, counting how often each item appears:

```alankar
words is split "the cat and the dog and the bird" by spaces
counts is count each word in words
show counts
show "the appears " joined with counts for "the" joined with " times"
```

```output
the: 3, cat: 1, and: 2, dog: 1, bird: 1
the appears 3 times
```

## Records

A **record** keeps several facts about one thing together, each with its own name, called a **field**:

```alankar
student is a person with name "Asha" and age 20
show student's name
add 1 to student's age
show student's age
show student
```

```output
Asha
21
a person with name Asha and age 21
```

The word after `a` (here `person`) is the kind of record: you choose it. A list of records is a small database:

```alankar
class is a list of (a pupil with name "Asha" and marks 91), (a pupil with name "Ravi" and marks 67), (a pupil with name "Dev" and marks 78)
for each pupil in class:
    show pupil's name joined with ": " joined with pupil's marks
for each top in every pupil in class whose marks are more than 75:
    show top's name joined with " did very well"
```

```output
Asha: 91
Ravi: 67
Dev: 78
Asha did very well
Dev did very well
```

## Common mistakes

**Asking for an item that isn't there.** A list of 3 items has no item 5. Alankar finds this while the program
runs, and stops with a message:

```alankar mistake
scores is a list of 70, 85, 90
show item 5 of scores
```

```error
Line 2: 'show item 5 of scores'. There is no item 5: the list has 3 items. Check the length first, with 'the length of'.
```

**Mixing kinds in one list.** A list holds one kind of value, all numbers or all text:

```alankar mistake
mixed is a list of 1, "two", 3
```

```error
Line 1: 'mixed is a list of 1, "two", 3'. Every item of a list must have the same kind, but '"two"' is text and '1' is a whole number. A list holds values of one kind, so 'for each' can treat them all alike. Make all the items the same kind, for example all numbers or all text.
```

**Looking up a key that isn't in the table.** This is found while the program runs, too:

```alankar mistake
prices is a table of "pen" to 15
show prices for "pencil"
```

```error
Line 2: 'show prices for "pencil"'. There is no "pencil" in prices.
```

## Exercises

1. Make a list of five temperatures, and show the highest one. (Hint: `sorted from largest to smallest`, then
   `item 1`.)
2. Make a table of three friends' birthdays (as text, such as `"12 May"`), and show one friend's birthday.
3. Make a list of records for three books, each with a title and a number of pages, and show the titles of the
   books with more than 300 pages.

## Answers

**1.**

```alankar
temperatures is a list of 21, 25, 19, 30, 24
highest is item 1 of (temperatures sorted from largest to smallest)
show highest
```

```output
30
```

**2.**

```alankar
birthdays is a table of "Asha" to "12 May", "Ravi" to "3 June", "Dev" to "28 October"
show "Ravi's birthday is " joined with birthdays for "Ravi"
```

```output
Ravi's birthday is 3 June
```

**3.**

```alankar
books is a list of (a book with title "Small Stories" and pages 120), (a book with title "The Long Road" and pages 540), (a book with title "Rivers" and pages 310)
for each big in every book in books whose pages are more than 300:
    show big's title
```

```output
The Long Road
Rivers
```

Next: [Lesson 6: Your own sentences](06-your-own-sentences.md).

---
title: "Decisions"
order: 3
description: "Doing different steps in different cases, with if, otherwise and depending on"
---

# Lesson 3: Decisions

So far every program has done the same steps every time. Real programs decide: if the person is old enough, do
this; otherwise, do that. In this lesson your programs make decisions.

## if

`if` checks a **condition**, something that is either yes or no. The steps moved in below it, by four spaces, run
only when the condition is yes:

```alankar
temperature is 32
if temperature is more than 30:
    show "It's hot today"
    show "Drink some water"
show "Have a good day"
```

```output
It's hot today
Drink some water
Have a good day
```

The `if` line ends with a colon (`:`). The colon says: the lines moved in below belong to me. The last line,
`show "Have a good day"`, isn't moved in, so it always runs.

Change the first line to `temperature is 20` and run it again: only `Have a good day` is shown.

## Comparing

These are the ways to compare two values:

| Written | Yes when |
| --- | --- |
| `a is b` | they are the same |
| `a is not b` | they are different |
| `a is more than b` | a is bigger |
| `a is less than b` | a is smaller |
| `a is at least b` | a is bigger, or the same |
| `a is at most b` | a is smaller, or the same |

## otherwise

`otherwise:` gives the steps for when the condition is no. It is lined up with its `if`:

```alankar
ask "How old are you?" and call it age
if age is at least 18:
    show "You can vote"
otherwise:
    show "You can vote in " joined with 18 minus age joined with " years"
```

```input
15
```

```output
How old are you? You can vote in 3 years
```

## More than two cases

`otherwise if` checks another condition when the first is no. Alankar checks them in order, and does the first
one that is yes:

```alankar
marks is 72
if marks is at least 90:
    show "Grade A"
otherwise if marks is at least 75:
    show "Grade B"
otherwise if marks is at least 50:
    show "Grade C"
otherwise:
    show "Try again"
```

```output
Grade C
```

## and, or, not

Conditions can be joined. `and` needs both to be yes; `or` needs at least one; `not` turns yes into no:

```alankar
age is 25
has_ticket is yes
if age is at least 18 and has_ticket:
    show "Come in"
day is "Sunday"
if day is "Saturday" or day is "Sunday":
    show "It's the weekend"
if not has_ticket:
    show "Please buy a ticket"
```

```output
Come in
It's the weekend
```

`yes` and `no` are values too: `has_ticket is yes` gives the name a yes-or-no value.

## A short if

When there is only one step, it can go on the same line, after a comma:

```alankar
score is 120
if score is more than 100, show "New record!"
```

```output
New record!
```

## depending on

When you compare one value with many possible values, `depending on` is clearer than a long chain of
`otherwise if`:

```alankar
day is "Tuesday"
depending on day:
    when it is "Saturday" or "Sunday":
        show "No school"
    when it is "Friday":
        show "Almost the weekend"
    otherwise:
        show "School day"
```

```output
School day
```

It works with ranges of numbers too:

```alankar
marks is 81
depending on marks:
    when it is from 90 to 100:
        show "A"
    when it is from 75 to 89:
        show "B"
    otherwise:
        show "C"
```

```output
B
```

## Common mistakes

**Forgetting the colon.** A line that starts a group of steps must end with `:`:

```alankar mistake
age is 20
if age is at least 18
    show "adult"
```

```error
Line 2: 'if age is at least 18'. This line starts a group of steps, so it needs a colon at the end. The colon shows that the lines moved in below it belong to it. Add a : at the end of the line.
```

**Comparing with symbols.** Comparisons are written in words too:

```alankar mistake
age is 20
if age > 18:
    show "adult"
```

```error
Line 2: 'if age > 18:'. I don't understand the character '>'. Outside of quoted text, a sentence can only contain words, numbers, commas, colons and round brackets. If it is meant to be shown, put it inside double quotes, like "this".
```

**Comparing a number with text.** A number and a piece of text can never be the same, so Alankar says so:

```alankar mistake
age is 20
if age is "20":
    show "twenty"
```

```error
Line 2: 'if age is "20":'. I can't compare a whole number with text. 'age' is a whole number and '"20"' is text. If you meant the number, remove the quotes: 20.
```

## Exercises

1. Give `number` the value 7, and show `even` if it is even or `odd` if it isn't. (Hint: a number is even when
   the remainder of dividing it by 2 is 0.)
2. Ask for a temperature, and show `cold` below 10, `warm` from 10 to 25, and `hot` above 25.
3. Ask for a password, and show `Welcome` if it is `"open sesame"`, and `Wrong password` otherwise.

## Answers

**1.**

```alankar
number is 7
if the remainder of number divided by 2 is 0:
    show "even"
otherwise:
    show "odd"
```

```output
odd
```

**2.** For a person who types 18:

```alankar
ask "What is the temperature?" and call it temperature
if temperature is less than 10:
    show "cold"
otherwise if temperature is at most 25:
    show "warm"
otherwise:
    show "hot"
```

```input
18
```

```output
What is the temperature? warm
```

**3.** For a person who types `open sesame`:

```alankar
ask "Password?" and call it password
if password is "open sesame":
    show "Welcome"
otherwise:
    show "Wrong password"
```

```input
open sesame
```

```output
Password? Welcome
```

Next: [Lesson 4: Repeating](04-repeating.md).

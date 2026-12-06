---
title: "Repeating"
order: 4
description: "Doing steps again and again: a number of times, while something is true, or counting through numbers"
---

# Lesson 4: Repeating

Computers are good at doing the same thing many times without getting tired. A group of steps that runs again
and again is called a **loop**. Alankar has three kinds.

## A number of times

`do this ... times:` runs the steps moved in below it that many times:

```alankar
do this 3 times:
    show "hip hip hooray"
```

```output
hip hip hooray
hip hip hooray
hip hip hooray
```

## Counting through numbers

`for each ... from ... to ...:` gives a name each number in turn, and runs the steps once for each:

```alankar
for each number from 1 to 5:
    show number times number
```

```output
1
4
9
16
25
```

It can count down too, and the steps can use other names. This adds up the numbers from 1 to 100:

```alankar
for each n from 3 down to 1:
    show n
show "Lift off!"
total is 0
for each i from 1 to 100:
    add i to total
show "1 plus 2 plus ... plus 100 is " joined with total
```

```output
3
2
1
Lift off!
1 plus 2 plus ... plus 100 is 5050
```

## While something is true

`while` runs the steps again and again, as long as its condition is yes. The condition is checked before each
time round:

```alankar
savings is 100
years is 0
while savings is less than 200:
    multiply savings by 1.1
    add 1 to years
show "Your savings double in " joined with years joined with " years"
```

```output
Your savings double in 8 years
```

Make sure something in the steps changes the condition; otherwise the loop never ends. (If that happens, press
Ctrl+C in the terminal to stop the program.)

A `while` loop is the right choice for asking until the answer is right:

```alankar
ask "Guess my number (1 to 10):" and call it guess
while guess is not 7:
    ask "No. Try again:" and call it guess
show "Yes, it's 7!"
```

```input
3
9
7
```

```output
Guess my number (1 to 10): No. Try again: No. Try again: Yes, it's 7!
```

## Leaving early, and skipping

`stop` leaves the loop straight away. `skip` skips the rest of the steps this time round, and goes on to the next:

```alankar
for each n from 1 to 10:
    if n is 3, skip
    if n is 6, stop
    show n
show "done"
```

```output
1
2
4
5
done
```

## Loops inside loops

The steps of a loop can include another loop. Move it in once more:

```alankar
for each row from 1 to 3:
    line is ""
    for each column from 1 to 4:
        line is line joined with "*"
    show line
```

```output
****
****
****
```

## Common mistakes

**Forgetting to move the steps in.** The steps that belong to a loop must be moved in below it, by four spaces:

```alankar mistake
do this 3 times:
show "hello"
```

```error
Line 1: 'do this 3 times:'. Nothing is moved in below this line. A line that ends with a colon starts a group of steps, and those steps are written below it, moved in by four spaces. Add the steps below it, each starting with four spaces.
```

**Moving in a line that doesn't belong to anything.** Only a line after one that ends with a colon is moved in:

```alankar mistake
show "hello"
    show "world"
```

```error
Line 2: 'show "world"'. This line is moved in, but nothing above it starts a group of steps. Only steps that belong to an if, repeat or teach sentence are moved in. Remove the spaces at the start of the line.
```

**skip or stop outside a loop.** They only make sense inside one:

```alankar mistake
show "hello"
stop
```

```error
Line 2: 'stop'. 'stop' is only used inside a loop, and this line isn't inside one. 'stop' leaves a loop early. Move it into the steps of a 'do this ... times', 'repeat', 'while' or 'for each' loop.
```

## Exercises

1. Show the 7 times table: `7`, `14`, `21`, up to `70`.
2. Show every number from 1 to 20 that can be divided by 3.
3. Starting from 1, keep doubling a number until it is more than 1000, and show how many doublings it took.

## Answers

**1.**

```alankar
for each n from 1 to 10:
    show 7 times n
```

```output
7
14
21
28
35
42
49
56
63
70
```

**2.**

```alankar
for each n from 1 to 20:
    if the remainder of n divided by 3 is 0:
        show n
```

```output
3
6
9
12
15
18
```

**3.**

```alankar
number is 1
doublings is 0
while number is at most 1000:
    multiply number by 2
    add 1 to doublings
show doublings
```

```output
10
```

Next: [Lesson 5: Lists and tables](05-lists-and-tables.md).

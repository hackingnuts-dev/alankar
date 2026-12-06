---
title: "Your own sentences"
order: 6
description: "Teaching Alankar new sentences (what other languages call functions), giving back answers, and testing them"
---

# Lesson 6: Your own sentences

When you do the same steps in several places, you can teach Alankar a new sentence that does them, and then use
it like any other sentence. Other programming languages call this a **function**. In Alankar it reads like
English: you teach it once, and then you say it.

## Teaching a sentence

`to ...:` teaches a sentence. The steps moved in below it say what it does:

```alankar
to cheer:
    show "Hip hip"
    show "Hooray!"

cheer
cheer
```

```output
Hip hip
Hooray!
Hip hip
Hooray!
```

## Giving it a value

A sentence can be given a value to work with. In `to greet a person:`, the word after `a` (here `person`) is
the name the value has inside the steps:

```alankar
to greet a person:
    show "Hello, " joined with person joined with "!"

greet "Asha"
greet "Ravi"
```

```output
Hello, Asha!
Hello, Ravi!
```

## Giving back an answer

`give back` finishes the sentence and hands an answer back to where it was used. Then the sentence can be used as
a value, after `show`, in maths, anywhere:

```alankar
to double a number:
    give back number times 2

show double 21
show double 5 plus 1
answer is double 100
show answer
```

```output
42
11
200
```

A sentence can give back different answers in different cases. It stops at the first `give back` it reaches:

```alankar
to describe a temperature:
    if temperature is less than 10:
        give back "cold"
    if temperature is less than 25:
        give back "mild"
    give back "hot"

show describe 5
show describe 18
show describe 31
```

```output
cold
mild
hot
```

## Several values, and values with a usual setting

A sentence can take more values, each with its own name after `with`. A value can have a usual setting, used
when it is left out:

```alankar
to greet a person with greeting "Hello":
    show greeting joined with ", " joined with person

greet "Ravi"
greet "Asha" with greeting "Good morning"
```

```output
Hello, Ravi
Good morning, Asha
```

## A sentence that works on a list

A taught sentence can take any kind of value, a list included:

```alankar
to total up a group:
    sum is 0
    for each score in group:
        add score to sum
    give back sum

show total up a list of 70, 85, 90
```

```output
245
```

## A sentence can use itself

A sentence can use itself on a smaller value, until it reaches one simple enough to answer straight away. The
factorial of a number is that number times every smaller number down to 1:

```alankar
to factorial a number:
    if number is at most 1:
        give back 1
    give back number times factorial (number minus 1)

show factorial 5
show factorial 10
```

```output
120
3628800
```

## Testing your sentences

`test that` checks a sentence gives the right answer. The checks run when you type `alankar test program.alk`, and
are skipped when the program is simply run, so you can keep them in the program:

```alankar
to double a number:
    give back number times 2

test that double 21 is 42
test that double 0 is 0
show double 4
```

```output
8
```

## Common mistakes

**Using a sentence's names outside it.** The names inside a taught sentence belong to it alone:

```alankar mistake
to double a number:
    result is number times 2
    give back result

show double 3
show result
```

```error
Line 6: 'show result'. I don't know the name 'result'. Give it a value first, for example 'result is 5', or write 'ask for result'. If you meant the word itself, put it in double quotes: "result".
```

**Giving a sentence the wrong kind of value.** Its steps say what it can work with: `double` multiplies, so it
needs a number:

```alankar mistake
to double a number:
    give back number times 2

show double "five"
```

```error
Line 2: 'give back number times 2'. I can't do maths with text. 'number' is text, and 'times' needs numbers. 'number' is what the sentence is given, and where it is used, it is given text. Give it a number there.
```

**Starting a sentence with a word Alankar already uses:**

```alankar mistake
to show a number:
    give back number
```

```error
Line 1: 'to show a number:'. 'show' already starts one of Alankar's own sentences, so a taught sentence can't start with it. Then 'show ...' could mean two different things. Choose another first word, for example 'to greet a person:'.
```

## Exercises

1. Teach `square a number`, which gives back the number times itself, and show the square of 12.
2. Teach `parity of a number` to give back the text `"even"` or `"odd"`, and use it in a loop to describe the
   numbers from 1 to 4.
3. Teach `largest in a list` that gives back the biggest number in a list without using `sorted`, and add two
   `test that` lines for it.

## Answers

**1.**

```alankar
to square a number:
    give back number times number

show square 12
```

```output
144
```

**2.**

```alankar
to parity of a number:
    if the remainder of number divided by 2 is 0:
        give back "even"
    give back "odd"

for each n from 1 to 4:
    show n joined with " is " joined with parity of n
```

```output
1 is odd
2 is even
3 is odd
4 is even
```

**3.**

```alankar
to largest in a list:
    biggest is item 1 of list
    for each number in list:
        if number is more than biggest:
            biggest is number
    give back biggest

test that largest in a list of 3, 9, 4 is 9
test that largest in a list of 5 is 5
show largest in a list of 12, 48, 7
```

```output
48
```

Next: [Lesson 7: Files](07-files.md).

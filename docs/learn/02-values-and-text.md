---
title: "Values and text"
order: 2
description: "Giving values names, changing them, joining text, and asking the person questions"
---

# Lesson 2: Values and text

A **value** is a piece of information: a number such as `42` or `3.5`, or text such as `"Asha"`. In this lesson
you give values names, change them, join text together, and ask the person using your program to type something.

## Giving a value a name

`is` gives a value a name. After that, the name stands for the value:

```alankar
price is 250
show price
show price times 2
```

```output
250
500
```

A name is one word. It can have letters, digits and underscores (`total`, `price2`, `first_name`), and it starts
with a letter. Choose names that say what the value is: `price` is clearer than `p`.

## Changing a value

A name can be given a new value later. These all change it:

```alankar
total is 5
add 10 to total
show total
subtract 3 from total
show total
multiply total by 2
show total
total is 100
show total
```

```output
15
12
24
100
```

`set total to 100` and `change total to 100` mean the same as `total is 100`. Use whichever reads best.

## Whole numbers and decimals

A number with a point in it is a **decimal**. Dividing always gives a decimal:

```alankar
show 10 divided by 4
show 2.5 times 2
show 10 divided by 3 rounded to 2 decimal places
show the remainder of 10 divided by 3
```

```output
2.5
5
3.33
1
```

`with 2 decimal places` shows a number with exactly two digits after the point, as prices are written:

```alankar
price is 3.5
show price with 2 decimal places
```

```output
3.50
```

## Joining text

`joined with` puts two values together, one after the other. The value can be text or a number:

```alankar
name is "Ravi"
age is 12
show "Hello, " joined with name
show name joined with " is " joined with age joined with " years old"
```

```output
Hello, Ravi
Ravi is 12 years old
```

Notice the spaces inside the quotes: `"Hello, "` ends with a space, so there is a space before `Ravi`. Alankar
joins exactly what you give it.

A few more things you can do with text:

```alankar
word is "hello"
show word in capitals
show the length of word
show "Hello World" in small letters
show "cat" with "c" replaced by "b"
```

```output
HELLO
5
hello world
bat
```

## Asking the person a question

`ask` shows a question, waits for the person to type an answer and press Enter, and gives the answer a name:

```alankar
ask "What is your name?" and call it name
show "Hello, " joined with name
```

If the person types `Asha`:

```input
Asha
```

the program shows:

```output
What is your name? Hello, Asha
```

(On the screen, `Asha` appears after the question, where the person typed it.)

When you use the answer in maths, Alankar treats it as a number, and asks again if the person types something
that isn't one:

```alankar
ask "How many apples?" and call it apples
ask "How much is one apple?" and call it price
show "That costs " joined with apples times price
```

```input
4
15
```

```output
How many apples? How much is one apple? That costs 60
```

## Common mistakes

**Using a name before giving it a value.** Alankar only knows a name once it has been given a value:

```alankar mistake
show total
total is 5
```

```error
Line 1: 'show total'. I don't know the name 'total'. Give it a value first, for example 'total is 5', or write 'ask for total'. If you meant the word itself, put it in double quotes: "total".
```

**A misspelled name.** Alankar suggests the name you probably meant:

```alankar mistake
name is "Asha"
show nmae
```

```error
Line 2: 'show nmae'. I don't know the name 'nmae'. Did you mean 'name'?
```

**Changing the kind of value a name holds.** A name keeps one kind of value for its whole life: if it starts as
a number, it stays a number:

```alankar mistake
age is 12
age is "twelve"
```

```error
Line 2: 'age is "twelve"'. I can't give 'age' a text value. 'age' was given a whole number on line 1, and a name keeps one kind of value for its whole life. Use a new name for the text.
```

## Exercises

1. Give the names `length` and `width` the values 8 and 5, and show the area of the rectangle (length times
   width).
2. Ask the person for their name and their favourite food, and show one sentence that uses both, such as
   `Asha likes mangoes`.
3. A pen costs 15. Ask how many pens the person wants, and show the total price with 2 decimal places.

## Answers

**1.**

```alankar
length is 8
width is 5
show length times width
```

```output
40
```

**2.** For a person who types `Asha` and `mangoes`:

```alankar
ask "What is your name?" and call it name
ask "What is your favourite food?" and call it food
show name joined with " likes " joined with food
```

```input
Asha
mangoes
```

```output
What is your name? What is your favourite food? Asha likes mangoes
```

**3.** For a person who wants 3 pens:

```alankar
price is 15
ask "How many pens?" and call it pens
show "Total: " joined with pens times price with 2 decimal places
```

```input
3
```

```output
How many pens? Total: 45.00
```

Next: [Lesson 3: Decisions](03-decisions.md).

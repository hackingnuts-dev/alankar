---
title: "Windows and buttons"
order: 8
description: "Programs with a window: buttons, text boxes, labels and lists, and steps that run when something is clicked"
---

# Lesson 8: Windows and buttons

The programs so far talk in the terminal. Most programs people use have a **window**, with buttons to click and
boxes to type in. Alankar makes real windows, on Windows and on Linux, with a few sentences.

The examples in this lesson open a window and wait for you to click, so try them yourself: `alankar run` each
one. (The documentation's tests build them, to check they are right, but can't click them for you.)

## A window

`create a window called ...` makes a window, and `add` puts things in it, each on a row of its own, top to
bottom:

```alankar build-only
create a window called Greeter, 300 by 200
add a label called prompt showing "What is your name?"
add a text box called name_box
add a button called hello showing "Say hello"
add a label called answer
```

You see a window 300 wide and 200 high, titled Greeter, with a question, a box to type in, a button and an empty
label below it. Nothing happens when you click the button yet: the program doesn't say what should.

## When something is clicked

`when ... is clicked:` gives the steps that run each time the button is clicked. A control's text is read and
changed with `'s text`:

```alankar build-only
create a window called Greeter, 300 by 200
add a label called prompt showing "What is your name?"
add a text box called name_box
add a button called hello showing "Say hello"
add a label called answer

when hello is clicked:
    set answer's text to "Hello, " joined with name_box's text joined with "!"
```

Type `Asha` in the box and click the button: the label below says `Hello, Asha!`.

The program doesn't end after its last line: it waits for clicks until the window is closed.

## A counter

Names given values at the top are there for every click, and keep their values between clicks:

```alankar build-only
create a window called Counter, 250 by 150
add a label called shown showing "0"
add a button called more showing "Add one"
add a button called reset showing "Start again"

count is 0

when more is clicked:
    add 1 to count
    set shown's text to count

when reset is clicked:
    count is 0
    set shown's text to count
```

## Lists and menus

A **list** control shows a list of lines; `add ... to` adds one, and `clear` empties it. A **menu** sits at the top
of the window:

```alankar build-only
create a window called Shopping, 320 by 400
add a text box called thing
add a button called add_item showing "Add"
add a list called basket
add a menu called file with clear_all and quit

when add_item is clicked:
    if thing's text is not "":
        add thing's text to basket
        set thing's text to ""

when clear_all is clicked:
    clear basket

when quit is clicked:
    close Shopping
```

`close Shopping` closes the window, and the program ends when its last window closes.

## A row of buttons

`add a row of buttons` puts several buttons side by side. `when a button is clicked:` runs for any of them, with
`button` holding the text of the one that was clicked. (`rounded` makes the number read from it a whole
number, which a random whole number needs.)

```alankar build-only
create a window called Dice, 300 by 150
add a row of buttons showing "4", "6", "12" and "20"
add a label called result showing "Choose a die"

when a button is clicked:
    sides is the number in button rounded
    set result's text to "You rolled " joined with a random whole number from 1 to sides
```

## Common mistakes

**Using a control that wasn't added.** A `when` must name a control the program adds:

```alankar mistake
create a window called Greeter
add a button called hello showing "Hi"

when helo is clicked:
    show "clicked"
```

```error
Line 4: 'when helo is clicked:'. There is no window or control called 'helo'. Did you mean 'hello'?
```

**Adding a control before there is a window:**

```alankar mistake
add a button called hello showing "Hi"
```

```error
Line 1: 'add a button called hello showing "Hi"'. There is no window to put this in yet. A button, text box, label, list or menu goes in the window made last. Make a window above it first, for example 'create a window called Calculator'.
```

## Exercises

1. Make a window with a text box, a button showing `Shout`, and a label. Clicking the button shows what was typed,
   in capitals, in the label.
2. Make a window with two text boxes and a button showing `Add`, which shows the sum of the two numbers typed in
   them in a label.

## Answers

**1.**

```alankar build-only
create a window called Shouter, 300 by 200
add a text box called words
add a button called shout showing "Shout"
add a label called loud

when shout is clicked:
    set loud's text to words's text in capitals
```

**2.**

```alankar build-only
create a window called Adder, 300 by 220
add a text box called first
add a text box called second
add a button called sum showing "Add"
add a label called total

when sum is clicked:
    set total's text to the number in first's text plus the number in second's text
```

To make it safe when someone types a word instead of a number, wrap the maths in `try to ...; if that fails:`
(lesson 10 shows how).

Next: [Lesson 9: The internet and data](09-internet-and-data.md).

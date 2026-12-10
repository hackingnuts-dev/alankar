---
title: "Your first program"
order: 1
description: "What a program is, how to write one in Alankar, and how to run it"
---

# Lesson 1: Your first program

A **program** is a list of steps for the computer to follow, one after another, from the top. In most
programming languages the steps are written in symbols and short code words. In Alankar they are written as
plain English sentences, one sentence on each line.

You don't need to know anything about programming to start. You need Alankar installed (see
[Install](../../README.md#install)) and a text editor: Notepad is fine, and VS Code is better, because Alankar's
extension colours your sentences and points at mistakes as you type.

## Saying hello

Make a new file called `hello.alk` (Alankar programs end in `.alk`), and write this one line in it:

```alankar
show "Hello, world"
```

Save it. Then open a terminal in the same folder, and type:

    alankar run hello.alk

Alankar reads your program, turns it into a real program for your computer, and runs it. You see:

```output
Hello, world
```

That's a whole program. `show` writes something on the screen. The words in double quotes, `"Hello, world"`, are
**text**: Alankar shows text exactly as you wrote it, without the quotes.

## More than one line

A program can have as many lines as you like. They run in order, top to bottom:

```alankar
show "Good morning"
show "Today we are learning Alankar"
show "Goodbye"
```

```output
Good morning
Today we are learning Alankar
Goodbye
```

## Numbers

Numbers are written without quotes, and Alankar can work things out with them. Maths is written in words:

```alankar
show 2 plus 3
show 10 minus 4
show 6 times 7
show 7 divided by 2
```

```output
5
6
42
3.5
```

`show 2 plus 3` shows `5`, the answer. If you put the same thing in quotes, it is text, and it is shown as it is:

```alankar
show "2 plus 3"
```

```output
2 plus 3
```

## Notes for people

A line that starts with `note:` is for people reading the program. Alankar skips it. Notes help you remember what
your program is for:

```alankar
note: This program says hello.
show "Hello"
```

```output
Hello
```

## Building a program to keep

`alankar run` builds the program and runs it straight away. It remembers what it built, so running the same
program again, unchanged, starts at once; change anything (the program, a file it uses, or Alankar itself) and it
is built again. `alankar clear-runs` makes it forget them. `alankar build hello.alk` builds it and keeps it: on
Windows you get `hello.exe`, and on Linux a program called `hello`. You can give it to someone else, and it runs
on their computer without Alankar.

## Common mistakes

**A word spelled wrong.** Alankar doesn't recognise the sentence, and suggests what you might have meant:

```alankar mistake
shwo "Hello, world"
```

```error
Line 1: 'shwo "Hello, world"'. I don't recognise this sentence. Did you mean 'show'?
```

**A missing quote.** Text must start and end with a double quote:

```alankar mistake
show "Hello, world
```

```error
Line 1: 'show "Hello, world'. This text has no closing quote. Text must start and end with a double quote ("). Add a " at the end of the text.
```

**Symbols for maths.** Alankar writes maths in words, so `+` is a mistake:

```alankar mistake
show 2 + 3
```

```error
Line 1: 'show 2 + 3'. Alankar writes maths in words, not with '+'. '+' is written 'plus'. Write 'plus' instead of '+'.
```

Every message starts with the line number and the line itself, so you know exactly where to look.

## Exercises

1. Write a program that shows your name.
2. Write a program that shows three lines: a greeting, the number of days in a week worked out as `5 plus 2`, and
   a goodbye.
3. Write a program that shows how many minutes there are in a day (there are 24 hours, each of 60 minutes).

## Answers

**1.** Any name works; this one shows Asha:

```alankar
show "Asha"
```

```output
Asha
```

**2.**

```alankar
show "Hello"
show 5 plus 2
show "Goodbye"
```

```output
Hello
7
Goodbye
```

**3.**

```alankar
show 24 times 60
```

```output
1440
```

Next: [Lesson 2: Values and text](02-values-and-text.md).

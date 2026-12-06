---
title: "Reference: Problems and tests"
order: 8
description: "When something goes wrong, and checking a program works"
generated: true
---

# Problems and tests

When something goes wrong, and checking a program works.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [try](#try), [fail](#fail), [test](#test), [pretend](#pretend), [exit](#exit).

## try

Tries to do one sentence. If it fails (a file can't be read, text isn't a number, a taught sentence says "fail with ..."), the steps moved in below it are done instead, and the program carries on.

Examples:

```alankar fragment
try to read the file notes.txt; if that fails:
```

Every way to write it (the first is the usual one):

- `try to {sentence}; if that fails:`

Gaps: `{sentence}` is a whole sentence.

## fail

Says that something has gone wrong, with a message. A "try to ...; if that fails:" around it (here, or where the taught sentence was used) handles it; otherwise the program stops and shows the message.

Examples:

```alankar fragment
fail with "Not enough money"
```

Every way to write it (the first is the usual one):

- `fail with {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## test

A check that the program works, run by "alankar test program.alk" (and skipped when the program is simply run). Each test shows passed or FAILED, and a failed "is" test shows the real value.

Examples:

```alankar fragment
test that double 21 is 42
```

Every way to write it (the first is the usual one):

- `test that {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## pretend

For the program's tests ('alankar test'): replaces a real part with a pretend one, so the tests don't depend on what is on this computer, the internet or the AI. Reading the file gives this text (and the file exists); writing to it, adding to it or deleting it changes only the pretend file, never the real one. Getting the page gives this text. Asking the AI gives this answer (to that question, or to any question). When the program is simply run, it does nothing.

Examples:

```alankar fragment
while testing, pretend the file notes.txt says "hi"
while testing, pretend the page at "https://example.com" says "Hello"
while testing, pretend the AI answers "Paris" to "What is the capital of France?"
while testing, pretend the AI answers "yes"
```

Every way to write it (the first is the usual one):

- `while testing, pretend the file {file} says {value}`
- `while testing, pretend the page at {value} says {value}`
- `while testing, pretend the ai answers {value} to {value}`
- `while testing, pretend the ai answers {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## exit

Ends the whole program straight away. "with code 3" is the number the program hands back to whatever started it: 0 means all went well, and other numbers usually mean something went wrong.

Examples:

```alankar fragment
stop the program with code 3
stop the program
```

Every way to write it (the first is the usual one):

- `stop the program with code {value}`
- `stop the program`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

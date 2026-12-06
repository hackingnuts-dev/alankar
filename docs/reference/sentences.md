---
title: "Reference: Your own sentences"
order: 7
description: "Teaching Alankar new sentences, and using code written in other languages"
generated: true
---

# Your own sentences

Teaching Alankar new sentences, and using code written in other languages.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [teach](#teach), [give](#give), [private](#private), [use](#use).

## teach

Teaches Alankar a new sentence. The steps moved in below it say what the sentence does; the word after "a" names the value it is given. Use it anywhere by writing its words, for example "show double 21". The same sentence works for any kind of value its steps can handle. Named values come after "with", each with the value used when it is left out: 'to greet a person with greeting "Hello":', used as 'greet "Asha"' or 'greet "Asha" with greeting "Hi"'. A taught sentence works on the real thing it is given, as "for each" works on the list's own items: "jump player" changes the player, and a new value its steps give the value ("change number to number times 2") goes back into the name, the field or the item of a list it was given. To change a copy instead, give it one: "jump a copy of player". The same thing can't be given twice in one use (give a copy for one of them), and a value fixed with "is always", or frozen, can't be given to a sentence that changes it.

Examples:

```alankar fragment
to double a number:
to greet a person:
to greet a person with greeting "Hello":
```

Every way to write it (the first is the usual one):

- `to {words} a {name} with {value}:`
- `to {words} an {name} with {value}:`
- `to {words} a {name}:`
- `to {words} an {name}:`
- `to {words} with {value}:`
- `to {words}:`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

## give

Inside a taught sentence: finishes it and hands back an answer to wherever the sentence was used. "give each" hands back one answer of many instead, and carries on: the sentence then makes its answers one at a time, only when they are asked for, so it can be used like a list ("for each number in count up to 3:"), even one that never ends. Given a name ("numbers is count up to 1000000"), its answers are still made only when first asked for, and kept: "for each" takes them one at a time, and using the name as a list (its length, an item, showing it) makes the rest.

Examples:

```alankar fragment
give back number times 2
give each count
```

Every way to write it (the first is the usual one):

- `give back {value}`
- `give each {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## private

In a file other programs use: keeps a taught sentence or a fixed value for this file's own sentences, so a program that uses the file can't use it (or clash with it).

Examples:

```alankar fragment
keep total private to this file
```

Every way to write it (the first is the usual one):

- `keep {words} private to this file`

Gaps: `{words}` is one or more plain words (the name of a sentence you taught).

## use

"use the C function abs" lets the program use a function written in C, from the C library that comes with every program ("abs of minus 5", "pow of 2 and 10"), or from a .obj or .lib file next to the program, saying in words what it takes and gives back: "use the C function cube from maths.obj, which takes a whole number and gives back a whole number". "use the shapes package, version 1" uses a package: Alankar files shared with others, kept in a packages folder next to the program (or above it) as packages/shapes/1.0.0/shapes.alk; version 1 is the newest 1.x.y, 1.2 the newest 1.2.x, 1.2.3 exactly that. The version chosen is written to alankar.lock and used from then on ("alankar update" chooses again). A folder is one project: its programs share one alankar.lock, so they all use the same version of each package, and a program asking for a version that doesn't fit the one locked is refused. "use the Python function median from statistics, which takes a list of decimal numbers and gives back a decimal number" uses a function from any Python library through the Python bridge ("median of scores"); besides the kinds a C function knows, it can take and give back a list of whole numbers, decimal numbers or text, and "a Python value" (anything else Python makes, which the program keeps and gives back to Python, and "show" writes as Python would). "use the Python method upper, which takes text and gives back text" calls a method on the first value it is given. "as letters" gives a Python function another name in this program, for a Python name that is one of Alankar's own words (list, sum) or isn't a plain word. Python runs inside the program, so these run at Python speed, and the compiler says so; a Python error is a failure ("try to ... if that fails"). Otherwise: uses the sentences taught in another Alankar file, with its fixed values ('is always'), choices and variants, as if they were taught here. The file is found next to this one. A file used this way only teaches sentences and fixes values. Anything it keeps private ('keep ... private to this file') can't be used here.

Examples:

```alankar fragment
use the sentences from shapes.alk
use the sentences from lib/shapes.alk
use the C function abs
use the shapes package, version 1
use the C function sqrt from the C library
use the Python function median from statistics, which takes a list of decimal numbers and gives back a decimal number
use the Python method upper, which takes a Python value and gives back text
use the Python function list from builtins as letters, which takes text and gives back a list of text
```

Every way to write it (the first is the usual one):

- `use the sentences from {file}`
- `use the {name} package, version {value}`
- `use the {name} package`
- `use the c function {name} from the c library`
- `use the c function {name} from {file}, which {words}`
- `use the c function {name}, which {words}`
- `use the c function {name}`
- `use the python function {name} from {file} as {name}, which {words}`
- `use the python function {name} from {file}, which {words}`
- `use the python function {name} from {file}`
- `use the python method {name} as {name}, which {words}`
- `use the python method {name}, which {words}`
- `use the python method {name}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

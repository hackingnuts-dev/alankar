---
title: "Reference: Showing, names and values"
order: 1
description: "Showing things, giving names values, and how a program works"
generated: true
---

# Showing, names and values

Showing things, giving names values, and how a program works.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [show](#show), [same_line](#same-line), [set](#set), [always](#always), [unpack](#unpack), [freeze](#freeze), [inspect](#inspect), [mode](#mode).

## show

Writes a value on the screen, then moves to a new line.

Examples:

```alankar fragment
show "Hello, world"
show total
```

Every way to write it (the first is the usual one):

- `show {value}`
- `print {value}`
- `display {value}`
- `say {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## same-line

Writes a value on the screen and stays on that line, so what is shown next comes straight after it (with no space between). "rub out the last letter shown" takes back the letter just before where the next one will go, as Backspace does when typing; it can't go back past the start of the line.

Examples:

```alankar fragment
show key without a new line
rub out the last letter shown
```

Every way to write it (the first is the usual one):

- `show {value} without a new line`
- `show {value} without a newline`
- `rub out the last letter shown`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## set

Gives a name a value, to remember and use later. A name keeps one kind of value (text or number) for its whole life. "change item 2 of numbers to 5" changes one item of a list, in place; "change item 3 of planets's x to 4.5" changes a field of one record in a list.

Examples:

```alankar fragment
total is 5
set greeting to "Hello"
change student's name to "Asha R"
set prices for "pen" to 20
change item 2 of numbers to 5
change item 3 of planets's x to 4.5
```

Every way to write it (the first is the usual one):

- `change item {value} of {value} to {value}`
- `set item {value} of {value} to {value}`
- `{target} is {value}`
- `set {target} to {value}`
- `let {target} be {value}`
- `change {target} to {value}`
- `set {target} for {value} to {value}`
- `change {target} for {value} to {value}`
- `{target} for {value} is {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## always

Gives a name a value that never changes. Any later change is a mistake, and taught sentences can use it too (when its value is written out, like 7 or "text").

Examples:

```alankar fragment
days is always 7
days is always a list of "Mon", "Tue"
```

Every way to write it (the first is the usual one):

- `{name} is always {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## unpack

Gives several names a value at once, from the parts of a list or a record. With "parts", each name but the last takes one item and the last takes the rest of the list; a record's fields go to the names that match them. With "items", each name takes exactly one item (the list must have that many).

Examples:

```alankar fragment
first and rest are the parts of numbers
name and age are the parts of student
x, y and z are the items of point
```

Every way to write it (the first is the usual one):

- `{names} are the parts of {value}`
- `{names} are the items of {value}`

Gaps: `{names}` is one or more names, with "and" or commas between them; `{value}` is a value: quoted text, a number, a name, or maths with them.

## freeze

From this line on, a name's value can't be changed: it isn't given a new value, and nothing is added to, taken from or changed inside its list, set, table or record. Write it at the left edge of the program (or of a taught sentence's steps), not inside an if or a loop. To change a frozen list, make a copy: "new_scores is a copy of scores" (or give a sentence that changes it "a copy of scores").

Examples:

```alankar fragment
freeze scores
```

Every way to write it (the first is the usual one):

- `freeze {name}`

Gaps: `{name}` is one name.

## inspect

Shows a name (or any value) together with its value, such as "total is 5": a quick way to see what is going on inside a program while it runs.

Examples:

```alankar fragment
show me the value of total
```

Every way to write it (the first is the usual one):

- `show me the value of {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## mode

Changes how the whole program works; written at the left edge, usually at the top. Whole-number maths that goes past the largest (or smallest) whole number always stops the program with a message instead of quietly giving a wrong answer; "use wrapping maths" lets it wrap round instead, as the processor does (9223372036854775807 plus 1 is -9223372036854775808), for programs such as hashes that want that. "use strict mode": warnings (such as steps that can never run) are mistakes; and every step of decimal maths is rounded on its own (otherwise "a times b plus c" may be worked out as one fused step, rounded once, on processors that can), so a decimal answer is the same on every computer. "use exact decimals": decimal numbers are kept exactly, digit by digit, as money needs (0.10 times 3 is 0.30, and 0.1 plus 0.2 is exactly 0.3); they can have about 17 digits.

Examples:

```alankar fragment
use strict mode
use exact decimals
use wrapping maths
```

Every way to write it (the first is the usual one):

- `use strict mode`
- `use exact decimals`
- `use wrapping maths`

---
title: "Reference: Decisions"
order: 4
description: "Doing different steps in different cases"
generated: true
---

# Decisions

Doing different steps in different cases.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [if](#if), [otherwise](#otherwise), [depending](#depending), [when](#when), [make](#make).

## if

Does the steps moved in below it only when the condition is yes. An "otherwise:" lined up with it gives the steps for when it is no. A short form does one sentence after a comma.

Examples:

```alankar fragment
if age is at least 18:
if total is more than 100, show "big"
```

Every way to write it (the first is the usual one):

- `if {value}:`
- `if {value}, {sentence}`

Gaps: `{sentence}` is a whole sentence; `{value}` is a value: quoted text, a number, a name, or maths with them.

## otherwise

Comes straight after the steps of an if, lined up with it, and gives the steps for when the if's condition is no. "otherwise if" checks another condition first.

Examples:

```alankar fragment
otherwise:
otherwise if age is at least 13:
```

Every way to write it (the first is the usual one):

- `otherwise:`
- `otherwise if {value}:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## depending

Chooses steps by comparing one value with several cases, each written as "when it is ...:" below it. An "otherwise:" at the end handles every other value. For choices and yes/no, every case must be handled.

Examples:

```alankar fragment
depending on day:
```

Every way to write it (the first is the usual one):

- `depending on {value}:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## when

Inside "depending on": the steps for when the value is this one ("when it is 3:"), any of several ("when it is 6 or 7:"), or within a range ("when it is from 90 to 100:").

Examples:

```alankar fragment
when it is 3:
when it is from 90 to 100:
```

Every way to write it (the first is the usual one):

- `when it is from {value} to {value}:`
- `when it is {value}:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## make

Checks that something is true while the program runs. If it isn't, the program stops and says which line. Use it for things that should always be true, to catch mistakes early.

Examples:

```alankar fragment
make sure total is more than 0
```

Every way to write it (the first is the usual one):

- `make sure {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

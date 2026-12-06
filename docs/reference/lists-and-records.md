---
title: "Reference: Lists, tables and records"
order: 6
description: "Many values together, and new kinds of value"
generated: true
---

# Lists, tables and records

Many values together, and new kinds of value.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [append](#append), [remove](#remove), [choices](#choices), [variant](#variant), [remember](#remember).

## append

Puts a value on the end of a list, so the list grows by one item ("to the start of" puts it first). With "take the first item from", a list works as a queue; with "take the last item from", as a stack.

Examples:

```alankar fragment
add 5 to the end of scores
add 0 to the start of queue
```

Every way to write it (the first is the usual one):

- `add {value} to the end of {target}`
- `add {value} to the start of {target}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## remove

Takes a value out: an item of a list or set (the first one that matches), or a key (and its value) of a table. If it isn't there, nothing changes.

Examples:

```alankar fragment
remove "red" from colours
```

Every way to write it (the first is the usual one):

- `remove {value} from {target}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## choices

Makes a new kind of value that is always one of the choices listed. The choices are then used as values, and 'depending on' checks that every choice is handled.

Examples:

```alankar fragment
light is one of red, amber, green
```

Every way to write it (the first is the usual one):

- `{name} is one of {names}`

Gaps: `{name}` is one name; `{names}` is one or more names, with "and" or commas between them.

## variant

Makes a new kind of value that is one of several kinds of record, each with its own fields. Each is made like a record ("a circle with radius 2"). 'depending on' with 'when it is a circle:' says which one a value is (every kind must be handled), and inside that case its fields can be used; 'if thing is a circle:' does too.

Examples:

```alankar fragment
a shape is a circle with radius, or a square with side
a result is a success with value, or a failure with reason
```

Every way to write it (the first is the usual one):

- `a {name} is {value}`
- `an {name} is {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## remember

Keeps a record, to ask questions of later with "every": "remember a student with name "Asha" and marks 88", then "show every student whose marks are more than 80, sorted by name". "forget every student whose marks are less than 40" lets those go. They last while the program runs; "keep what is remembered" keeps them after it ends, in a database: a file beside the program (shop.exe keeps them in shop.data) unless ALANKAR_DATABASE names another, an SQLite database ("sqlite:school.db") or PostgreSQL ("postgresql://user:password@localhost/school"), with no change to the program. Values are never written into a query: each is given to the database on its own. "keep what is remembered, encrypted" keeps them in the file encrypted (libsodium: a key made from a password, given in ALANKAR_RECORDS_PASSWORD or typed when asked, each record sealed on its own); a program that uses the healthcare pillar, or remembers patients (a patient, visit, appointment, diagnosis, prescription, medication, allergy, admission, symptom or vaccination), keeps them encrypted without being told, unless it says "keep what is remembered, unencrypted".

Examples:

```alankar fragment
remember a student with name "Asha" and marks 88
forget every student whose marks are less than 40
keep what is remembered
keep what is remembered, encrypted
```

Every way to write it (the first is the usual one):

- `keep what is remembered, encrypted`
- `keep what is remembered, unencrypted`
- `keep what is remembered`
- `remember {value}`
- `forget {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

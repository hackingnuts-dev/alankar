---
title: "Reference: Asking the person"
order: 3
description: "Asking the person using the program to type something"
generated: true
---

# Asking the person

Asking the person using the program to type something.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [ask](#ask).

## ask

Asks the person using the program to type an answer, and remembers it under a name. If the program does maths with the answer it is a number (the program asks again until a number is typed); otherwise it is text. The kind of number comes from how it is used: a whole number only where the program needs one (to count with, as in "do this n times" or "for each number from 1 to n", as an item's position, or for a remainder: typing 2.5 then asks again); otherwise a decimal, so plain maths and comparisons accept 5.5 (a whole number typed, such as 4, is still shown as 4); a huge whole number if it is used with huge ones. "as a whole number", "as a decimal" or "as an exact decimal" says which, and always wins. A whole number typed for a decimal that a decimal can't hold exactly (one with more than 15 or so digits) is refused, saying why: asked again, or in strict mode the program stops.

Examples:

```alankar fragment
ask for age
ask for a and b
ask "What is your name?" and call it name
ask for age as a whole number
ask "Price?" and call it price as a decimal
```

Every way to write it (the first is the usual one):

- `ask for {names} as a whole number`
- `ask for {names} as whole numbers`
- `ask for {names} as a decimal`
- `ask for {names} as decimals`
- `ask for {names} as an exact decimal`
- `ask for {names} as exact decimals`
- `ask {value} and call it {name} as a whole number`
- `ask {value} and call it {name} as a decimal`
- `ask {value} and call it {name} as an exact decimal`
- `ask {value} and call it {name}`
- `ask for {names}`
- `ask the user for {names}`

Gaps: `{name}` is one name; `{names}` is one or more names, with "and" or commas between them; `{value}` is a value: quoted text, a number, a name, or maths with them.

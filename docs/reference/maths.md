---
title: "Reference: Maths on names"
order: 2
description: "Changing the number a name holds, and algebra"
generated: true
---

# Maths on names

Changing the number a name holds, and algebra.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [add](#add), [subtract](#subtract), [multiply](#multiply), [divide](#divide), [symbols](#symbols).

## add

Adds a number to the value a name holds. "add a and b" adds two values and remembers the answer as result.

Examples:

```alankar fragment
add 10 to total
add a and b
```

Every way to write it (the first is the usual one):

- `add {value} to {target}`
- `add {value} and {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## subtract

Takes a number away from the value a name holds.

Examples:

```alankar fragment
subtract 5 from total
```

Every way to write it (the first is the usual one):

- `subtract {value} from {target}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## multiply

Multiplies the value a name holds by a number (or a matrix by another matrix: "multiply matrix a by matrix b" makes a the product).

Examples:

```alankar fragment
multiply total by 3
multiply matrix a by matrix b
```

Every way to write it (the first is the usual one):

- `multiply matrix {target} by matrix {value}`
- `multiply {target} by {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## divide

Divides the value a name holds by a number. The answer is a decimal number.

Examples:

```alankar fragment
divide total by 2
```

Every way to write it (the first is the usual one):

- `divide {target} by {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## symbols

Lets the program do algebra: each name becomes a symbol, an expression that stands for itself, so x squared plus 3 times x minus 4 is an expression (shown x^2 + 3x - 4), not a number. Expressions are worked on exactly, with fractions (x divided by 3 is x/3) and square roots (the solutions of x squared is 2 are -sqrt(2) and sqrt(2)): "f expanded" multiplies out the brackets, "f factored" puts them back, "f where x is 2" puts a value in for a symbol, "the value of f" is it as a decimal number, "the derivative of f" and "the integral of f" (with "with respect to x" when f has several symbols, and "from 0 to 1" for a definite integral) do calculus, and "the solutions of x squared is 2" (or of f, meaning f is 0; "for x" if it has several symbols) are the real solutions, smallest first. Two expressions are the same ("is") when they are equal once multiplied out.

Examples:

```alankar fragment
use the symbols x and y
use the symbol t
```

Every way to write it (the first is the usual one):

- `use the symbols {names}`
- `use the symbol {name}`

Gaps: `{name}` is one name; `{names}` is one or more names, with "and" or commas between them.

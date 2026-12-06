---
title: "Ask for a number safely"
order: 3
description: "Keep asking until the person types a number that makes sense"
---

# Ask for a number safely

When an answer is used in maths, `ask` already asks again until the person types a number. To check more than
that (a whole number, in a range), ask for the text, and check it yourself:

```alankar
to typed_age with question "How old are you?":
    repeat forever:
        ask question and call it typed
        try to age is the number in typed; if that fails:
            age is minus 1
        if age is at least 0 and age is at most 130 and age is age rounded:
            give back age rounded
        show "Please type your age as a whole number, such as 12."

age is typed_age
show "In ten years you will be " joined with age plus 10
```

If the person types `twelve`, then `12.5`, then `12`:

```input
twelve
12.5
12
```

```output
How old are you? Please type your age as a whole number, such as 12.
How old are you? Please type your age as a whole number, such as 12.
How old are you? In ten years you will be 22
```

How it works: `the number in` fails on text that isn't a number, so `try` catches it. `repeat forever` asks
again and again, and `give back` leaves as soon as the answer is right. `age is age rounded` checks it is a
whole number.

---
title: "Reference: Repeating"
order: 5
description: "Doing steps again and again"
generated: true
---

# Repeating

Doing steps again and again.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [repeat](#repeat), [while](#while), [for](#for), [stop](#stop), [skip](#skip).

## repeat

Does the steps moved in below it a set number of times. "stop" leaves early, and "skip" goes straight on to the next time round.

Examples:

```alankar fragment
do this 3 times:
repeat 10 times:
```

Every way to write it (the first is the usual one):

- `do this {value} times:`
- `repeat {value} times:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## while

Does the steps moved in below it again and again, as long as the condition is yes. The condition is checked before each time round. "repeat forever:" never ends by itself: a "stop" inside it leaves.

Examples:

```alankar fragment
while count is at most 5:
repeat forever:
```

Every way to write it (the first is the usual one):

- `while {value}:`
- `repeat forever:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## for

Does the steps moved in below it once for every item of a list, in order, with the item under the name given. "for each number from 1 to 5:" counts instead (both ends included; "from 10 down to 1" counts down). The name is the list's own item, not a copy: changing it ("change planet's x to 0", "change item 1 of row to 0", "add 0 to the end of row") changes the item in the list itself, whatever kind of item it is, and so does giving the name a new value ("change number to 0", "add 1 to number"). Going through a table's keys, a channel's messages or a sentence's answers there is no list item, so the name can't be given a new value there. (A name given an item, "row is item 1 of grid", is a copy.) With ", at the same time" the items are shared out among the computer's cores and done side by side, in no particular order: then the steps can't change a name from outside the loop ("skip" still goes on to the next item; use a channel to collect answers).

Examples:

```alankar fragment
for each score in scores:
for each number from 1 to 5:
for each photo in photos, at the same time:
```

Every way to write it (the first is the usual one):

- `for each {name} from {value} down to {value}:`
- `for each {name} in {value}, at the same time:`
- `for each {name} in {value}:`
- `for each {name} from {value} to {value}:`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## stop

Leaves the loop it is in straight away; the program carries on after the loop.

Examples:

```alankar fragment
stop
```

Every way to write it (the first is the usual one):

- `stop`

## skip

Skips the rest of the steps this time round the loop, and goes on to the next time round.

Examples:

```alankar fragment
skip
```

Every way to write it (the first is the usual one):

- `skip`

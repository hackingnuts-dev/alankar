---
title: "Reference: Time, waiting and doing things at once"
order: 12
description: "Waiting, timing, and doing several things at once"
generated: true
---

# Time, waiting and doing things at once

Waiting, timing, and doing several things at once.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [wait](#wait), [measure](#measure), [together](#together), [start](#start), [send](#send).

## wait

Pauses the program for a while before the next step.

Examples:

```alankar fragment
wait 1 second
wait 0.5 seconds
```

Every way to write it (the first is the usual one):

- `wait {value} seconds`
- `wait {value} second`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## measure

Does the steps moved in below it and measures how long they take. On its own it then shows "That took 0.012 seconds."; with "and call it seconds" it gives that name the time instead (a decimal number of seconds), to show or compare.

Examples:

```alankar fragment
measure how long this takes:
measure how long this takes and call it seconds:
```

Every way to write it (the first is the usual one):

- `measure how long this takes and call it {name}:`
- `measure how long this takes:`

Gaps: `{name}` is one name.

## together

Does each step moved in below it at the same time as the others, each in a thread of its own, and carries on below when every one has finished. The steps can all use the same names, but a name one step changes can't be used by another (to pass values between them, send them through a channel), so they never get in each other's way.

Examples:

```alankar fragment
do these at the same time:
```

Every way to write it (the first is the usual one):

- `do these at the same time:`

## start

Starts one sentence, and does the steps moved in below it while that sentence runs, so slow work (getting a web page, waiting, asking the AI) doesn't hold everything else up. When the steps are done, the program waits for the sentence to finish too, and then carries on. The sentence can be written with -ing: "start getting the page at ..., and meanwhile:". The steps can't use a name the sentence changes until after them.

Examples:

```alankar fragment
start waiting 1 second, and meanwhile:
start getting the page at "https://example.com", and meanwhile:
```

Every way to write it (the first is the usual one):

- `start {sentence}, and meanwhile:`

Gaps: `{sentence}` is a whole sentence.

## send

Puts a value on a channel ("results is a channel"), for whoever takes it ("the next message from results"); values are taken in the order they were sent. Steps that run at the same time can all send to the same channel: it is how they pass values to each other.

Examples:

```alankar fragment
send total to results
send total to the results channel
```

Every way to write it (the first is the usual one):

- `send {value} to the {name} channel`
- `send {value} to {target}`

Gaps: `{name}` is one name; `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

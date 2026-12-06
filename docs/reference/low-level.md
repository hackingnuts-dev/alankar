---
title: "Reference: Debugging and the machine"
order: 24
description: "Pausing to look inside, processor instructions, and Alankar OS"
generated: true
---

# Debugging and the machine

Pausing to look inside, processor instructions, and Alankar OS.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [pause](#pause), [machine](#machine), [power](#power).

## pause

When the program runs in the debugger ("alankar debug program.alk", or Run and Debug in VS Code), it pauses here: you can ask for the value of any name ("show me the value of total"), go on one line at a time ("next"), or carry on ("go on"). When the program is simply run, it does nothing.

Examples:

```alankar fragment
pause here
```

Every way to write it (the first is the usual one):

- `pause here`

## machine

Runs processor instructions written directly, x86-64 assembly in Intel's way of writing it, one instruction per line below it, moved in. A whole-number name written in braces ({total}) is given to the instructions in a register, and whatever the instructions leave there is its new value. Every register the instructions mention is saved by the compiler, so they can be used freely. Only for programs built for windows or bare metal, both x86-64 computers (put them inside "if building for windows:" in a program also built for other computers).

Examples:

```alankar fragment
run these machine instructions:
```

Every way to write it (the first is the usual one):

- `run these machine instructions:`

## power

Restarts the computer, or switches it off, straight away (bare metal only: Alankar OS is the only thing running, so the program is what decides). Anything still to be shown is shown first. Built for Windows, a board or the web it is refused: a program there shares the computer with others, and only the person using it decides when it restarts.

Examples:

```alankar fragment
restart the computer
switch the computer off
```

Every way to write it (the first is the usual one):

- `restart the computer`
- `switch the computer off`
- `switch off the computer`

---
title: "Reference: Other programs and the computer"
order: 18
description: "Running other programs, using them, and the computer"
generated: true
---

# Other programs and the computer

Running other programs, using them, and the computer.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [run](#run), [programs](#programs), [record](#record), [allow](#allow), [hardware](#hardware).

## run

Runs another program: the command is written as it would be typed in a terminal. With "and call it", what that program shows is given to the name as text, instead of being shown. If it can't be started, or it finishes with a code other than 0, that is a failure (see "try to").

Examples:

```alankar fragment
run the program "cmd /c echo hi" and call it printed
run the program "notepad notes.txt"
```

Every way to write it (the first is the usual one):

- `run the program {value} and call it {name}`
- `run the program {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## programs

Uses another program through Windows' UI Automation, as a screen reader does. "open the program" starts one and waits for its window; "the window titled" finds one already open. "type" types into its main text, or into a box by its name (what its label says); "fill in" fills boxes from a table of their names to text; "click" clicks a button, menu item, tab or tick box by its name; "press" presses keys ("ctrl+s", "enter", "tab", "alt+f4"). Every click, and every key that could change or send something, is shown and asked about first ("all" agrees to the rest that run). Never on websites (a browser's windows, web pages inside programs and links are refused), and never passwords (a box for a password or other secret is refused): the person does those. "the controls in" a window lists what can be clicked and typed into.

Examples:

```alankar fragment
open the program "notepad" and call it editor
type "Hello" into editor
type "Asha" into the box "Name" of form
fill in form with details
click "Save" in editor
press "ctrl+s" in editor
close the program window editor
```

Every way to write it (the first is the usual one):

- `open the program {value} and call it {name}`
- `type {value} into the box {value} of {value}`
- `type {value} into {value}`
- `fill in {value} with {value}`
- `click {value} in {value}`
- `press {value} in {value}`
- `close the program window {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## record

"keep a record of what happens" starts a record (a log) of the program, in the file log.txt (or in the file named: "... in the file app.log"); each line starts with the date and time. "record ..." adds a line to it. If the program stops with a message, the message is recorded too.

Examples:

```alankar fragment
keep a record of what happens
keep a record of what happens in the file app.log
record "The order was sent"
```

Every way to write it (the first is the usual one):

- `keep a record of what happens in the file {file}`
- `keep a record of what happens`
- `record {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## allow

Lets the program make safe changes to the computer it runs on: the power plan, the power mode and a program's priority ("set the power plan to ...", "set the power mode to best performance", "set the priority of this program to high"). It must be the program's first line, so whoever runs a program can see at the top that it changes the computer. Every change is put back when the program ends, however it ends (even if it is stopped from Task Manager), or at once with "undo the hardware changes". Nothing changes voltages, firmware or fans.

Examples:

```alankar fragment
allow hardware changes
```

Every way to write it (the first is the usual one):

- `allow hardware changes`

## hardware

Changes the computer, in a program that starts with "allow hardware changes": "set the power plan to "Balanced"" (a plan "the computer's power plans" lists), "set the power mode to best performance" (Windows 11's: best power efficiency, balanced or best performance), "set the priority of this program to high" (or of a running program, or a program's id: low, below normal, normal, above normal or high; never realtime, which can keep the mouse and keyboard waiting). Each is put back when the program ends; "undo the hardware changes" puts them all back at once.

Examples:

```alankar fragment
set the power mode to best performance
set the priority of this program to high
undo the hardware changes
```

Every way to write it (the first is the usual one):

- `set the power plan to {value}`
- `set the power mode to {words}`
- `set the priority of this program to {words}`
- `set the priority of {value} to {words}`
- `undo the hardware changes`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

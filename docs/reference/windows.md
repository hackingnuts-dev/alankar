---
title: "Reference: Windows and buttons"
order: 10
description: "Programs with windows, buttons and text boxes"
generated: true
---

# Windows and buttons

Programs with windows, buttons and text boxes.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [window](#window), [control](#control), [event](#event), [windows](#windows).

## window

Makes a window on the screen, with the name as its title ('showing "..."' gives it another title), and optionally its size inside, in points: ", 320 by 460" is 320 wide and 460 tall. Buttons, text boxes, labels, lists and menus added after it go in it, one row each, from top to bottom, and stretch when the window is made bigger. The window appears once the program's other steps are done; the program then waits for clicks (see "when ... is clicked") until the window is closed. A program with a window has no console of its own.

Examples:

```alankar fragment
create a window called Calculator
create a window called Shop, 400 by 300
create a window called shop showing "Corner Shop"
```

Every way to write it (the first is the usual one):

- `create a window called {name}, {value} by {value}`
- `create a window called {name} showing {value}`
- `create a window called {name}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## control

Adds a control to the window made last, on a row of its own: a button to click, a text box to type in, a label (text to read), a list of choices, or a row of buttons side by side. A control is named so the program can use it: "display's text" is what a text box, label or button shows ("set display's text to ..." changes it), "basket's choice" is the item chosen in a list ("" when none is), "basket's items" are all of a list's items, and 'add "Tea" to basket' adds one. A button shows its name unless 'showing ...' says what it shows. The buttons of a row have no names: "when a button is clicked:" handles them. "add a menu called file with save and quit" puts a File menu at the top of the window, with the items Save and Quit. A heading is a title over a part of the window (it shows its name unless 'showing ...' says what). A picture shows the picture file named ("hills.jpg", kept next to the program; "set hills's text to ..." shows another); pictures are shown in a page ("alankar build for web"), not yet in a Windows window. In a page, "hills's offset" moves a control down by that many points ("set hills's offset to shop's scroll times 0.5" while the page scrolls makes it move at half speed: parallax); in a Windows window it changes nothing.

Examples:

```alankar fragment
add a button called equals showing "="
add a text box called display
add a label called total showing "Total: 0"
add a list called basket
add a row of buttons showing "7", "8", "9" and "+"
add a menu called file with clear and quit
add a heading called welcome showing "Fresh bread every morning"
add a picture called hills showing "hills.jpg"
```

Every way to write it (the first is the usual one):

- `add a row of buttons showing {value}`
- `add a menu called {name} with {names}`
- `add a button called {name} showing {value}`
- `add a button called {name}`
- `add a text box called {name} showing {value}`
- `add a text box called {name}`
- `add a label called {name} showing {value}`
- `add a label called {name}`
- `add a list called {name}`
- `add a heading called {name} showing {value}`
- `add a heading called {name}`
- `add a picture called {name} showing {value}`

Gaps: `{name}` is one name; `{names}` is one or more names, with "and" or commas between them; `{value}` is a value: quoted text, a number, a name, or maths with them.

## event

The steps moved in below it run each time something happens in a window: a button or menu item is clicked, an item of a list is chosen, or a text box's text is changed by typing; in a page ("alankar build for web"), "when shop is scrolled:" runs as the page is scrolled, and "shop's scroll" is how far down it is, in points (in a Windows window it never happens, and "shop's scroll" is 0). "when a button is clicked:" runs for any button that has no steps of its own, and the name button holds the text it shows. These steps run after the program's other steps, as often as it happens, until the last window is closed; they are written at the left edge.

Examples:

```alankar fragment
when equals is clicked:
when a button is clicked:
when basket is chosen:
when display is changed:
when Calculator is scrolled:
```

Every way to write it (the first is the usual one):

- `when a button is clicked:`
- `when {name} is clicked:`
- `when {name} is chosen:`
- `when {name} is changed:`
- `when {name} is scrolled:`

Gaps: `{name}` is one name.

## windows

"close Calculator" closes a window (the program ends when the last one is closed). "clear basket" takes every item out of a list; "clear display" empties a text box or label.

Examples:

```alankar fragment
close Calculator
clear basket
```

Every way to write it (the first is the usual one):

- `close {name}`
- `clear {name}`

Gaps: `{name}` is one name.

---
title: "Make a window"
order: 7
description: "A window with a text box, a button and an answer"
---

# Make a window

A temperature converter: type degrees Celsius, click the button, and see degrees Fahrenheit.

```alankar build-only
create a window called Converter, 320 by 220
add a label called prompt showing "Degrees Celsius:"
add a text box called celsius
add a button called convert showing "Convert"
add a label called answer

when convert is clicked:
    typed_well is yes
    c is 0.0
    try to c is the number in celsius's text; if that fails:
        typed_well is no
    if typed_well:
        f is c times 9 divided by 5 plus 32
        set answer's text to celsius's text joined with " °C is " joined with f rounded to 1 decimal place joined with " °F"
    otherwise:
        set answer's text to "Please type a number, such as 37."
```

Type `37` and click Convert: the label says `37 °C is 98.6 °F`.

How it works: each `add` puts a control in the window, on a row of its own. `when convert is clicked:` runs
each time the button is clicked. `celsius's text` is what is typed in the box, and setting `answer's text`
changes the label.

(The tests build this recipe, to check it is right, but don't run it, since it waits for clicks.) More in
[lesson 8](../learn/08-windows-and-buttons.md).

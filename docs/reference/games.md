---
title: "Reference: Games"
order: 14
description: "Games: a window drawn 60 times a second, sprites, keys and sounds"
generated: true
---

# Games

Games: a window drawn 60 times a second, sprites, keys and sounds.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [game](#game), [frame](#frame), [fill](#fill), [draw](#draw), [animate](#animate), [hide](#hide), [face](#face), [move](#move), [apply](#apply), [bounce](#bounce), [keep](#keep), [pressed](#pressed), [full](#full), [closing](#closing).

## game

Makes the window a game is drawn in (a program has one), with the title shown after "showing" and its size inside in pixels: ", 960 by 540" is 960 wide and 540 tall (800 by 450 if no size is given). The steps under "every frame:" then run again and again, about 60 times a second, until the window is closed; the keys of the keyboard work in it, and pressing Escape closes it (unless the program uses the Escape key itself). Games are built on raylib, which "alankar install games" gets once. A program with a game window has no console of its own. "create a resizable game window" makes one that can be made bigger or smaller by dragging its edges, or maximized. The game keeps its own size: positions, "the screen width" and "the screen height" stay as they were made, and each frame is shown as big as fits, with black bars where the shapes differ; the mouse is worked back to the game's pixels. Any game window switches to full screen and back with F11 (unless the program uses the F11 key itself).

Examples:

```alankar fragment
create a game window showing "Coin Run", 960 by 540
create a game window, 800 by 600
create a resizable game window showing "Coin Run", 960 by 540
```

Every way to write it (the first is the usual one):

- `create a game window showing {value}, {value} by {value}`
- `create a game window showing {value}`
- `create a game window, {value} by {value}`
- `create a game window`
- `create a resizable game window showing {value}, {value} by {value}`
- `create a resizable game window showing {value}`
- `create a resizable game window, {value} by {value}`
- `create a resizable game window`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## frame

The steps moved in below it run once for every frame of the game, about 60 times a second, after the program's other steps, until the game window is closed. "the time since the last frame" is how long the frame before took, in seconds (about 0.017): moving something by its speed times that keeps it the same speed however fast the computer is. They are written at the left edge.

Examples:

```alankar fragment
every frame:
```

Every way to write it (the first is the usual one):

- `every frame:`

## fill

Fills the whole game window with one colour, covering everything drawn in this frame so far; usually the first step under "every frame:" (without it, each frame starts black). A colour is written as words (white, black, red, maroon, orange, gold, yellow, green, lime, dark green, sky blue, light blue, blue, dark blue, navy, purple, violet, dark purple, pink, magenta, cyan, beige, brown, dark brown, grey, light grey, dark grey), or is text: "#FF8800" (red, green and blue, in hexadecimal), or "the colour 255, 136, 0".

Examples:

```alankar fragment
fill the screen with sky blue
fill the screen with the colour 20, 24, 36
```

Every way to write it (the first is the usual one):

- `fill the screen with {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## draw

Draws in the game window, in this frame (so inside "every frame:"); what is drawn later goes on top. Positions are in pixels from the top-left corner of the window, x across and y down: a rectangle, a picture or text is placed by its top-left corner, and a circle by its middle. "draw text" writes any value, 24 pixels high unless ", size ..." says otherwise. "draw the picture" draws a PNG, JPEG, BMP or GIF file (next to the program), as big as it is unless a size is given; a picture that isn't there is drawn as a magenta and black square, with a warning, and the game goes on ("alankar assets missing game.alk" makes a placeholder). A colour is written as words ("in dark green") or is text (see "fill"). "draw" with a sprite draws it where it is, as it is (a hidden one isn't drawn); with a list of sprites, it draws each of them. A video made with "a video from" is drawn with "draw clip" (as big as fits in the window, in the middle) or "draw clip at x, y" (as big as it is), or "at x, y, width by height".

Examples:

```alankar fragment
draw player
draw a rectangle 200 by 40 in dark green at 0, 500
draw a circle of radius 12 in gold at 300, 200
draw a line from 0, 0 to 100, 50 in white
draw text "Score: 10" in white at 20, 20
draw text "Game over" in red at 300, 200, size 48
draw the picture "tree.png" at 400, 300
draw the picture "tree.png" at 400, 300, 64 by 64
draw clip
draw clip at 20, 20, 320 by 180
```

Every way to write it (the first is the usual one):

- `draw a rectangle {value} by {value} in {value} at {value}, {value}`
- `draw a circle of radius {value} in {value} at {value}, {value}`
- `draw a line from {value}, {value} to {value}, {value} in {value}`
- `draw text {value} in {value} at {value}, {value}, size {value}`
- `draw text {value} in {value} at {value}, {value}`
- `draw the picture {value} at {value}, {value}, {value} by {value}`
- `draw the picture {value} at {value}, {value}`
- `draw {value} at {value}, {value}, {value} by {value}`
- `draw {value} at {value}, {value}`
- `draw {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## animate

Moves a sprite (or each sprite in a list) on through the pictures in its file, so it seems to move: written under "every frame:", it shows each picture for its share of a second. A sprite made from a file with several pictures side by side ("a sprite from "runner.png" with 6 pictures at 100, 200") is animated; its "frame" is the one it shows, from 1.

Examples:

```alankar fragment
animate runner at 8 pictures a second
```

Every way to write it (the first is the usual one):

- `animate {value} at {value} pictures a second`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## hide

Hides a sprite (or each sprite in a list): it isn't drawn and touches nothing, as when a coin is collected. "change coin's hidden to no" shows it again.

Examples:

```alankar fragment
hide coin
if player touches coin, hide coin
```

Every way to write it (the first is the usual one):

- `hide {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## face

Turns a sprite (or each sprite in a list) to face left or right: facing left, its picture is drawn mirrored. Sprites start facing right, as their pictures are drawn.

Examples:

```alankar fragment
face player left
face player right
```

Every way to write it (the first is the usual one):

- `face {value} left`
- `face {value} right`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## move

Moves a sprite (or each in a list) by its speed: its "x speed" and "y speed" are in pixels a second, so it moves the same however fast frames come. Written under "every frame:", usually after "apply gravity" and before "keep ... out of".

Examples:

```alankar fragment
move player
```

Every way to write it (the first is the usual one):

- `move {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## apply

Gravity pulls a sprite (or each in a list) down, faster and faster: it adds to its "y speed" (980 pixels a second, each second, unless "of ..." says how strong). Written under "every frame:", before "move".

Examples:

```alankar fragment
apply gravity to player
apply gravity of 500 to balloons
```

Every way to write it (the first is the usual one):

- `apply gravity to {value}`
- `apply gravity of {value} to {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## bounce

When a sprite (or any in a list) goes past an edge of the game window, or into another sprite (or any in a list), it is put back just outside and its speed that way is turned round, as a ball bounces.

Examples:

```alankar fragment
bounce ball off the edges
bounce ball off paddle
```

Every way to write it (the first is the usual one):

- `bounce {value} off the edges`
- `bounce {value} off {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## keep

When a sprite (or any in a list) goes past an edge of the game window, or into another sprite (or any in a list), it is put back just outside and stops moving that way, as a player stops at a wall. Landing on top of one, or on the bottom of the window, makes its "standing" yes (until it next moves), so 'if player's standing is yes' says it can jump.

Examples:

```alankar fragment
keep player on the screen
keep player out of platforms
```

Every way to write it (the first is the usual one):

- `keep {value} on the screen`
- `keep {value} out of {value}`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## pressed

The steps moved in below it run when a key is pressed (once for each press, not while it is held down), or let go ("is released"), or when the left mouse button is clicked, or a controller's button is pressed: in the frame it happens, before the steps under "every frame:". Written at the left edge, in a program that makes a game window. Keys: the letters, the numbers, space, enter, escape, tab, backspace, insert, delete, home, end, page up, page down, up, down, left, right (the arrow keys), shift, control, alt, f1 to f12. A controller's buttons: a, b, x, y (as on an Xbox controller), up, down, left, right, start, back, left bumper, right bumper, left trigger, right trigger. A game whose steps use the escape key decides what it does; in any other, escape closes the window.

Examples:

```alankar fragment
when the space key is pressed:
when the left key is released:
when the mouse is clicked:
when the controller's a button is pressed:
```

Every way to write it (the first is the usual one):

- `when the {value} key is pressed:`
- `when the {value} key is released:`
- `when the mouse is clicked:`
- `when the controller's {value} button is pressed:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## full

"switch to full screen" makes the game window cover the whole screen, without its edges, from the next frame; "leave full screen" puts it back as it was. The game keeps its own size, shown as big as fits, with black bars. F11 does the same, unless the program uses the F11 key itself. Only in a program that makes a game window. In a browser, full screen only starts after a key press or a click.

Examples:

```alankar fragment
switch to full screen
leave full screen
```

Every way to write it (the first is the usual one):

- `switch to full screen`
- `leave full screen`

## closing

"close the game window" ends the game when this frame is finished: the steps after "every frame:" don't run again, and the program ends.

Examples:

```alankar fragment
close the game window
```

Every way to write it (the first is the usual one):

- `close the game window`

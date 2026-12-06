---
title: "Reference: Design and 3D"
order: 16
description: "Making shapes for 3D printing and design"
generated: true
---

# Design and 3D

Making shapes for 3D printing and design.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [hole](#hole), [carve](#carve), [join](#join), [round](#round), [moving](#moving), [rotating](#rotating), [scaling](#scaling), [export](#export), [viewing](#viewing).

## hole

Cuts a round hole into a shape (the design and 3D pillar): "through the top" goes all the way through, from the top down; "and depth 4 into the top" goes 4 millimetres in from where the hole meets the shape. The side is the top, bottom, front (the side nearest you, along y), back, left or right. Without "at", the hole is in the middle of that side; "at 5, 10" says where: x and y for the top and bottom, x and z for the front and back, y and z for the left and right. A hole that would miss the shape is a mistake.

Examples:

```alankar fragment
cut a hole of radius 3 through the top of plate
cut a hole of diameter 4 through the front of bracket at 15, 20
cut a hole of radius 2 and depth 4 millimetres into the top of block at 0, 5
```

Every way to write it (the first is the usual one):

- `cut a hole of radius {value} through the {words} of {target} at {value}, {value}`
- `cut a hole of radius {value} through the {words} of {target}`
- `cut a hole of diameter {value} through the {words} of {target} at {value}, {value}`
- `cut a hole of diameter {value} through the {words} of {target}`
- `cut a hole of radius {value} and depth {value} into the {words} of {target} at {value}, {value}`
- `cut a hole of radius {value} and depth {value} into the {words} of {target}`
- `cut a hole of diameter {value} and depth {value} into the {words} of {target} at {value}, {value}`
- `cut a hole of diameter {value} and depth {value} into the {words} of {target}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

## carve

Cuts one shape away from another (the design and 3D pillar): what is left of the second is the part outside the first. "plate minus peg" is the same, as a value. Cutting away all of a shape, or nothing of it, is a mistake.

Examples:

```alankar fragment
cut slot from plate
cut a cylinder of radius 2 and height 50 from block
```

Every way to write it (the first is the usual one):

- `cut {value} out of {target}`
- `cut {value} from {target}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## join

Joins one shape to another, making one solid where they touch or overlap (the design and 3D pillar). "plate plus post" is the same, as a value, and "the overlap of a and b" is only the part that is in both.

Examples:

```alankar fragment
join post to plate
```

Every way to write it (the first is the usual one):

- `join {value} to {target}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## round

Rounds a shape's edges into a curve of this radius (the design and 3D pillar): "the edges" are all of them; or "the top edges" (where the shape is highest), "the bottom edges" (where it meets the ground), "the vertical edges" (straight up and down). "bevel" cuts them off flat instead, this far in. A radius too big for the shape is a mistake.

Examples:

```alankar fragment
round the edges of plate by 1 millimetre
round the vertical edges of block by 2
bevel the top edges of plate by 0.5
```

Every way to write it (the first is the usual one):

- `round the {words} of {target} by {value}`
- `bevel the {words} of {target} by {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

## moving

Moves a shape (the design and 3D pillar): "by 10, 0, 5" is how far along x (right), y (away from you) and z (up), in millimetres; or one way: up, down, left, right, forwards (away from you) or backwards. "part moved up by 5" is a moved copy, as a value.

Examples:

```alankar fragment
move post up by 5 millimetres
move peg by 10, 0, 2.5
```

Every way to write it (the first is the usual one):

- `move {target} by {value}, {value}, {value}`
- `move {target} {words} by {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

## rotating

Turns a shape around the x, y or z axis (the line along it through 0, 0, 0), anticlockwise looking from the axis's positive end, so around the z axis turns it as seen from above. "part rotated by 90 degrees around the z axis" is a turned copy, as a value.

Examples:

```alankar fragment
rotate arm by 90 degrees around the z axis
```

Every way to write it (the first is the usual one):

- `rotate {target} by {value} degrees around the {words} axis`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

## scaling

Makes a shape this many times bigger (or smaller, below 1), from 0, 0, 0. "part scaled by 2" is a bigger copy, as a value.

Examples:

```alankar fragment
scale model by 0.5
```

Every way to write it (the first is the usual one):

- `scale {target} by {value}`

Gaps: `{target}` is a name, or a field of one (student's age); `{value}` is a value: quoted text, a number, a name, or maths with them.

## export

Saves a shape as a file, of the kind its name ends with: ".stl" (triangles, for any 3D printer's slicer), ".3mf" (triangles in millimetres, the newer printing format) or ".step" (the exact shape, for CAD programs such as FreeCAD, Fusion or SolidWorks). Curved surfaces are made of triangles no more than 0.01 millimetres from the true surface. "save part to ..." does the same.

Examples:

```alankar fragment
save bracket as "bracket.stl"
save bracket as "bracket.step"
```

Every way to write it (the first is the usual one):

- `save {value} as {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## viewing

Shows a shape in 3D in its own window (the design and 3D pillar), to look at from every side: drag with the mouse to turn it, use the wheel to come closer, drag with the right button to slide the view, press R to go back to the first view. The program waits until the window is closed (or Escape is pressed), then goes on. The ground has a grid of 10 millimetre squares, and x, y and z are drawn red, green and blue. It needs 'alankar install games' (raylib draws it). Given a scan (the healthcare pillar), it opens a viewer: the mouse wheel goes through the slices, dragging with the right button changes the contrast (1 to 4: lung, bone, soft tissue, brain), two clicks measure a distance in millimetres, the value under the mouse is shown, and A opens the About box: where the scan comes from, its licence and how to cite it. Given a heart signal (the healthcare pillar), it plays its trace live, as a monitor does: ten seconds of ECG paper at a time, each beat marked, the ones that look irregular in red with why, and the heart rate (Space pauses, Left and Right go five seconds back or on); every such window says "Educational tool, not a medical device". Given a place, a list of places or a route (the maps pillar), it shows them on a map, over land, lakes and borders: drag to move it, turn the wheel to come closer, R for all of it again; the map data's credit is in the corner.

Examples:

```alankar fragment
show bracket in a window
```

Every way to write it (the first is the usual one):

- `show {value} in a window`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

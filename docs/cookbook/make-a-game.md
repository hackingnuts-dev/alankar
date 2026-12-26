---
title: "Make a game"
order: 13
description: "A square to move with the arrow keys, and a star to catch"
---

# Make a game

A game draws its window again about 60 times a second. `every frame:` gives the steps for each time:

```alankar build-only
create a game window showing "Catch the star", 640 by 480

player is a sprite 40 by 40 in blue at 300, 400
star is a sprite 20 by 20 in gold at 100, 0
score is 0

every frame:
    fill the screen with black
    if the left key is down, change player's x to player's x minus 5
    if the right key is down, change player's x to player's x plus 5
    change star's y to star's y plus 3
    if star touches player:
        add 1 to score
        change star's y to 0
        change star's x to a random whole number from 20 to 600
    if star's y is more than 480:
        change star's y to 0
    draw player
    draw star
    draw text "Score: " joined with score in white at 10, 10
```

Run it: move the blue square with the left and right arrow keys to catch the falling star.

How it works: everything before `every frame:` runs once, to set the game up. A **sprite** is something drawn
in the game, with a position (`x` across, `y` down, in pixels from the top left). Each frame, the program fills
the window, moves things a little, checks whether they touch, and draws them again.

To let the player make the window bigger, write `create a resizable game window` instead: it can then be
dragged to any size or maximized, and the game is shown as big as fits, with black bars, keeping its own size
(so `x`, `y` and the screen width don't change). F11 switches any game window to full screen and back, and
`switch to full screen` and `leave full screen` do it from the program.

The games pillar can do much more: pictures, animation, sounds, gravity and bouncing. See the reference's
[games](../reference/games.md). (The tests build this recipe without running it, since it waits for keys.)

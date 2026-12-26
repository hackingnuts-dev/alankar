"""What the AI is told about games: the rules that matter most, the built-in sounds and pictures, and worked games.

Both guides use it: the full guide always (it is about everything), and the short one when the request or the
program is about a game (is_game), so a small model writing a times table doesn't pay for it. The worked games are
checked by the real compiler, and run hidden with keys pressed, in tests/test_ai_games.py: what the AI is shown
works.
"""

from __future__ import annotations

import re

RULES = """Games (a window drawn about 60 times a second; needs 'alankar install games'):
- The shape of every game: 'create a game window showing "Name", 960 by 540' at the left edge, then the setup
  (sprites, lists, numbers), then 'when the space key is pressed:' blocks, then 'every frame:' at the left edge
  with one frame's steps moved in below. Never a 'repeat forever:' or 'while' loop for a game.
- A window the player can resize or maximize: 'create a resizable game window showing "Name", 960 by 540'. The
  game keeps its own size (positions, the screen width and height don't change; it is shown as big as fits, with
  black bars). F11 switches any game window to full screen and back; 'switch to full screen' and 'leave full
  screen' do it from the program. Never work positions out from the window's size.
- Sprites are the game's things: 'hero is a sprite from "player.png" at 80, 440' (a picture; its size is the
  picture's) or 'wall is a sprite 200 by 20 in brown at 360, 380' (a coloured box). x and y are the top-left
  corner, y counting down from the top. Fields: x, y, width, height, x speed, y speed (pixels a second), hidden,
  standing, flipped: 'change hero's x speed to 240', 'hero's y'.
- Keep many of a thing in a list: 'enemies is an empty list', then 'add foe to the end of enemies'. 'move
  enemies', 'draw enemies' and 'player touches enemies' work on a whole list.
- Each frame, in this order: read the keys ('if the left key is down:'), 'apply gravity to hero', 'move hero',
  'keep hero out of platforms' (stops it; landing makes 'hero's standing' yes), 'keep hero on the screen', then
  the collisions, then the drawing ('fill the screen with light blue' first, then 'draw ...', later on top).
- Jump once a press: 'when the space key is pressed:' then 'if hero's standing:' then 'change hero's y speed to
  minus 560'. Shoot the same way: make a new sprite at the hero, give it an x speed, add it to a list.
- Something shot or caught: 'hide it' (a hidden sprite is not drawn and touches nothing). Never remove items from
  a list while going through it.
- Timing: 'subtract the time since the last frame from countdown' (seconds), then 'if countdown is less than 0:'.
- Negative numbers and speeds are written with 'minus' and digits: 'change foe's x speed to minus 120' or
  '0 minus speed' (never '-120', never 'minus one hundred twenty').
- Words on the screen: 'draw text "Score: " joined with score in white at 16, 10, size 24'.
- Sounds: 'play the sound "hit.wav"' (once), 'play the music "theme.ogg"' (over and over), 'stop the music'.
- Built-in sounds and pictures: a game may use any file name; a missing sound or picture doesn't stop it (it warns
  once and draws a magenta square), and 'alankar assets missing' (or Alankar Studio's Run > Create placeholders)
  makes it. The built-in ones are made for these names, so prefer them: pictures player.png (facing right),
  enemy.png (facing left), bullet.png, tile.png, coin.png, heart.png, explosion.png, powerup.png and
  background.png (player and enemy 32 by 48, bullet 16 by 6, tile 32 by 32, coin 24 by 24, heart 24 by 22,
  explosion 48 by 48, powerup 24 by 24, background 960 by 540: draw it first each frame, with 'draw the picture
  "background.png" at 0, 0'); sounds shot.wav, hit.wav, jump.wav, coin.wav, explosion.wav, powerup.wav,
  beep.wav. Never leave out a sound or picture because its file isn't there.
- Levels: a number 'level is 1'; when the score reaches 'level times 100', 'add 1 to level' and make the game
  faster. Game over: a yes/no 'playing is yes'; the frame's game steps go under 'if playing:', and when it is no,
  draw "Game over" (Escape closes a game)."""

# Worked games, each run by tests/test_ai_games.py with its window hidden and keys pressed. Original names only.
EXAMPLES = (
    ("A run-and-gun game: arrows run, space jumps, X shoots; enemies keep coming, with a score, lives, sounds and "
     "levels.",
     '''note: Jungle Run: arrows run, space jumps, X shoots. Stop the beetles before they reach you.
create a game window showing "Jungle Run", 960 by 540

note: what the runner stands on
platforms is an empty list
ground is a sprite 960 by 40 in dark green at 0, 500
branch is a sprite 220 by 18 in brown at 360, 380
add ground to the end of platforms
add branch to the end of platforms

runner is a sprite from "player.png" at 80, 440
beetles is an empty list
darts is an empty list
score is 0
lives is 3
level is 1
facing is 1
beetle_speed is 120
until_next is 1.5
playing is yes

when the space key is pressed:
    if runner's standing:
        change runner's y speed to minus 560
        play the sound "jump.wav"

when the x key is pressed:
    if playing:
        dart is a sprite from "bullet.png" at runner's x plus 8, runner's y plus 20
        change dart's x speed to 600 times facing
        add dart to the end of darts
        play the sound "shot.wav"

every frame:
    fill the screen with light blue
    if playing:
        note: run left and right, fall, and stand on the platforms
        change runner's x speed to 0
        if the left key is down:
            change runner's x speed to minus 240
            change facing to minus 1
            face runner left
        if the right key is down:
            change runner's x speed to 240
            change facing to 1
            face runner right
        apply gravity to runner
        move runner
        keep runner out of platforms
        keep runner on the screen

        note: a beetle comes in from the right every so often: sooner and faster each level
        subtract the time since the last frame from until_next
        if until_next is less than 0:
            beetle is a sprite from "enemy.png" at 930, 452
            change beetle's x speed to 0 minus beetle_speed
            add beetle to the end of beetles
            change until_next to 1.5 divided by level

        move darts
        move beetles
        for each dart in darts:
            if dart's x is more than the screen width:
                hide dart
            for each beetle in beetles:
                if dart touches beetle:
                    hide dart
                    hide beetle
                    add 10 to score
                    play the sound "hit.wav"
        for each beetle in beetles:
            if runner touches beetle:
                hide beetle
                subtract 1 from lives
                play the sound "explosion.wav"

        note: a new level every 100 points
        if score is at least level times 100:
            add 1 to level
            add 40 to beetle_speed
        if lives is at most 0:
            change playing to no

    draw platforms
    draw beetles
    draw darts
    draw runner
    draw text "Score: " joined with score in white at 16, 10, size 24
    draw text "Level: " joined with level in white at 420, 10, size 24
    draw text "Lives: " joined with lives in white at 820, 10, size 24
    if not playing:
        draw text "Game over: press Escape" in red at 260, 240, size 40
'''),
    ("A catching game: arrows move the basket; catch the falling coins.",
     '''note: Orchard Catch: move the basket with the arrows and catch the falling coins.
create a resizable game window showing "Orchard Catch", 640 by 480

basket is a sprite 80 by 20 in brown at 280, 440
coins is an empty list
caught is 0
until_next is 0.8

every frame:
    fill the screen with dark blue
    change basket's x speed to 0
    if the left key is down:
        change basket's x speed to minus 300
    if the right key is down:
        change basket's x speed to 300
    move basket
    keep basket on the screen

    subtract the time since the last frame from until_next
    if until_next is less than 0:
        coin is a sprite from "coin.png" at a random whole number from 20 to 600, 0
        change coin's y speed to 160
        add coin to the end of coins
        change until_next to 0.8

    move coins
    for each coin in coins:
        if basket touches coin:
            hide coin
            add 1 to caught
            play the sound "coin.wav"

    draw coins
    draw basket
    draw text "Caught: " joined with caught in white at 12, 10, size 24
'''),
)

_GAME_WORDS = re.compile(r"\b(games?|sprites?|every frame|game window|platformer|shooter|run-and-gun|run and gun|"
                         r"jump(s|ing)?|shoot(s|ing)?|enem(y|ies)|arcade|player|score|levels?|lives)\b", re.I)


def is_game(text: str) -> bool:
    """Whether a request (or a program) is about a game: then the short guide has the games section too."""
    return re.search(r"create a (resizable )?game window", text) is not None or len(set(m.group(0).lower() for m in _GAME_WORDS.finditer(text))) >= 2


def games_section() -> str:
    """The rules and the worked games, as both guides show them."""
    worked = "\n\n".join(f"Request: {request}\n```alankar\n{program}```" for request, program in EXAMPLES)
    return f"{RULES}\n\nWorked games (requests and the programs that answer them):\n\n{worked}"

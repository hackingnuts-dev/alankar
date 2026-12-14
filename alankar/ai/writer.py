"""`alankar write`: an English description in, a checked Alankar program out.

The AI is taught the language from the pattern table (the same single source
of truth the Reader and the editor use), so a sentence added there is known
to the AI too. Every program it writes goes through the real compiler's
checks; mistakes are sent back, in the compiler's own words, until the
program is clean or the attempts run out.
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass, field
from typing import Callable

from ..compiler import analyse
from ..kinds import Kind
from ..reader.tree import Show, TextLiteral
from ..reader.patterns import PatternTable, load_table
from ..reader.values import OPERATORS
from .games import games_section
from .openrouter import DEFAULT_MODEL, AIError, chat

Chat = Callable[[list[dict]], str]
CANNOT = "CANNOT:"


def language_guide(table: PatternTable | None = None) -> str:
    """Everything the language can say, described for the AI."""
    table = table or load_table()
    parts = []
    for s in table.sentences:
        forms = "\n".join(f"    {f.written}" for f in s.forms)
        examples = "\n".join(f"    {e}" for e in s.examples)
        parts.append(f"{s.name}: {s.meaning}\n  Forms (the first is the usual one):\n{forms}\n  Examples:\n{examples}")
    return "\n\n".join(parts)


def maths_guide() -> str:
    """What can go inside a value, described for the AI."""
    return "\n".join(f"  {o.written}: {o.meaning}\n    example: {o.example}" for o in OPERATORS)


def system_prompt(table: PatternTable | None = None) -> str:
    return f"""You write programs in Alankar, a programming language made of plain English sentences.
Alankar is still growing, so you must use ONLY the sentences and maths listed below. Anything not
listed (for example a kind of sentence other languages have) does not exist in Alankar yet.

Rules:
- One sentence per line. A sentence that ends with a colon (if, otherwise, the loops, teaching a sentence)
  owns the steps below it, moved in by four spaces. Nothing else is moved in.
- A taught sentence ("to double a number:") only sees the value it is given, its named values and its own
  names; it hands back an answer with "give back". Teach sentences at the top level, and never start one with
  a word Alankar already uses (show, say, add, set, repeat, use, keep, ...). One taught sentence works for any
  kind of value its steps can handle (a list of numbers or a list of text). It works on the real thing it is
  given, as 'for each' works on the list's own items: 'jump player' changes the player, and a new value it
  gives its input ('change number to number times 2') goes back into the name, field or list item it was
  given. To change a copy instead, give it one: 'jump a copy of player'. The same thing can't be given twice
  in one use ('combine x with extra a copy of x'), and a value fixed with 'is always' or frozen can't be given
  to a sentence that changes it.
- Text values go in double quotes: "like this". Numbers are written plainly: 5, 3.75.
- Maths is written in words, never with symbols: use plus, minus, times, divided by (not + - * /). Numbers
  stay as digits: 'minus 600', never 'minus six hundred'.
- A name is one word (letters, digits, underscores; starts with a letter). Give a name a value before using it.
- A name keeps one kind of value (text or number) for its whole life.
- A line starting with "note:" is a comment for people. Use a few to explain the program.

Information from the person using the program:
- When the program needs anything about the person running it or anything they would choose
  (their name, age, city, marks, prices, the numbers to work with, ...), get it with ask.
  NEVER make up example values such as "Alice", "John", 25 or 10 for things the person
  should type in.
- Use fixed values only for things the description itself gives (for example "a pen costs 15")
  or that never change (for example the number of days in a week).
- Ask a clear question: ask "What is your name?" and call it name
- An answer the program does maths with is a number; any other answer is text.

Showing results:
- Label everything the program shows, so the person knows what each line means:
  show "Total: " joined with total   (not just: show total)
  show "Average mark: " joined with average with 2 decimal places
- Show money and other decimals with "with 2 decimal places".

Choosing sentences:
- Something with several parts (a person, a product, an order): a record,
  'student is a person with name "Asha" and age 20', read with student's name.
- Many values of one kind: a list, gone through with 'for each'.
- Several cases of one value: 'depending on ...:' with 'when it is ...:' (ranges: 'when it is from 90 to 100:').
  A fixed set of options: 'size is one of small, medium, large'.
- Things that can go wrong (reading a file, turning typed text into a number with 'the number in'):
  'try to ...; if that fails:' with a friendly message in the steps below it.
- Something that must always be true: 'make sure ...'.
- Files: 'write ... to the file name.txt', 'add ... to the end of the file name.txt',
  'read the file name.txt and call it text'. Chance: 'a random whole number from 1 to 6'. Pauses: 'wait 1 second'.
- Counting through numbers: 'for each number from 1 to 10:' (or 'from 10 down to 1').
- Looking things up by a key: a table, 'prices is a table of "pen" to 15', read with 'prices for "pen"'.
  Values with no repeats: 'a set of ...'. Checking membership: 'if 85 is in scores:'.
- Choosing from a list: 'every score in scores that is more than 50', 'every student in class whose marks
  are more than 80, sorted by name'; a list worked out from another: 'a list of n times n for each n in numbers';
  how often each item appears: 'count each word in words'.
- Records to ask about later (the database pillar): 'remember a student with name "Asha" and marks 88', then
  'every student whose marks are more than 80, sorted by name' (without 'in'). Every comparison after 'whose'
  names a field on its own: 'every student whose marks are more than 80 and paid is yes'; if the program also has
  a name called 'paid', that is refused: write 'student's paid'. 'forget every student whose
  marks are less than 40'. They last while the program runs; for them to last after it (a website's bookings,
  orders, users), write 'keep what is remembered' at the left edge near the top: they are kept in a file beside
  the program, or the database ALANKAR_DATABASE names (SQLite, PostgreSQL), with no change to the program. Their
  fields are then text, numbers, yes or no, and dates. Never build a query yourself: there are none to write.
- A value that never changes: 'days is always 7'. A choice between two values: '"adult" if age is at least
  18, otherwise "minor"'. Whole-number division: 'the whole part of a divided by b'.
- Maths: 'the square root of x', 'the sine of 30 degrees', 'x rounded', 'x rounded to 2 decimal places'.
- Text over several lines: 'a new line'. Dates: '15 March 2024', 'today', 'the day of the week of d'.
  Saving data for other programs: 'x as JSON'. Reading JSON (a web API's answer, a .json file):
  'data is the JSON in page', then 'data's name', 'item 2 of data', 'for each day in data', 'the fields of data',
  'data's name as text', 'data's age as a whole number', 'data's marks as a list of numbers', 'data's prices as a
  table of numbers', 'data's ok as yes or no', 'if data's phone is null'; maths after 'as ...' goes in brackets.
- When the program teaches a sentence, add a 'test that ...' line or two for it
  (for example 'test that double 21 is 42'); they run with 'alankar test' and are skipped otherwise.
- A sentence with optional settings: named values with the value used when left out,
  'to greet a person with greeting "Hello":', used as 'greet name' or 'greet name with greeting "Hi"'.
- The same steps for every item: 'apply double to each number in numbers'. A sentence can be given to
  another one as a value: 'twice 3 with action double'. A sentence taught at the left edge of another's
  steps can use that sentence's names (a closure).
- Something that is one of several kinds, each with its own details: a variant,
  'a shape is a circle with radius, or a square with side', then 'depending on shape:' with
  'when it is a circle:' (its fields can be used inside that case). Different steps for each kind:
  'to speak a dog:' and 'to speak a cat:' (the right one is chosen for each pet).
- A detail that may be missing: give the field 'nothing' ('home nothing'), and read it with a fallback:
  'student's home's city, or "unknown" if nothing'.
- Taking a list apart: 'first and rest are the parts of numbers'. Waiting lines and stacks:
  'take the first item from queue', 'take the last item from stack', 'take the smallest item from jobs'.
- A list that must not change after it is set up: 'freeze scores'. A loop that ends only with 'stop':
  'repeat forever:'. Never write steps after 'give back', 'stop' or 'skip' in the same group: they can't run.
- Money and prices: put 'use exact decimals' at the top, so 0.10 times 3 is exactly 0.30. A program that
  must give the same decimal answers on every computer, with warnings as mistakes: 'use strict mode'. Whole
  numbers that go past about 9 billion billion stop the program; for numbers that big (factorials, 2 to the
  power of 100): 'total is 1 as a huge number'. Hashes that want whole numbers to wrap round: 'use wrapping maths'.
- Files and folders: 'this folder' (its files), 'the folder "data"', 'the file notes.txt exists',
  'make the folder "reports"', 'every file in this folder that ends with ".txt"'. 'delete the file "old.txt"'
  puts it in the Recycle Bin (it can be restored); 'delete the file "old.txt" permanently' removes it for good:
  write 'permanently' only when the file must really be gone (a recording the person asked to delete, a program's
  own scratch file), never just to tidy up. 'copy the file "a.txt" to "b.txt"' fails if "b.txt" is there already
  (check with 'the file ... exists' first); add ', replacing it' only when the program is meant to overwrite.
- Values from outside the program: 'the words typed after the program's name' (a list of text),
  'the setting HOME from the environment, or "unknown" if nothing'. Ending early with a code:
  'stop the program with code 1'.
- Other programs and the web: 'run the program "cmd /c dir" and call it listing',
  'get the page at "https://example.com" and call it page', inside 'try to ...; if that fails:'. To send
  something there (a POST): 'send booking to the page at "http://localhost:8000/book" and call it answer' (a
  record, list or table goes as JSON, which a website reads with "the form's guest"; text goes as it is).
- A record of what happened: 'keep a record of what happens' at the top, then 'record "..."'.
  Timing: 'measure how long this takes:' with the steps below it.
- Checking the shape of text: 'if code matches the pattern "###-??":' (* any text, ? one letter,
  # one digit), or 'matches the regular expression "[a-z]+@[a-z]+\\.com"'; 'the matches of the regular
  expression "[0-9]+" in text' finds them all.
- Other numbers: 'hexadecimal ff', 'x in binary', '12 bitwise and 10', '3 plus 4i' (complex),
  'a matrix of (1, 2), (3, 4)' with 'a times b', 'the bytes of "hi"'.
- Producing values one at a time (a sequence that may be long or never end): a taught sentence that uses
  'give each n' instead of 'give back', used with 'for each n in count up to 10:'. Never mix the two.
- Doing several slow things at once: 'do these at the same time:' with one step per line below it (each step
  may give its own name a value; read those names after the group). Waiting for one slow thing while doing
  others: 'start getting the page at address, and meanwhile:' (also 'start waiting 2 seconds',
  'start asking the AI ...'). Steps that run at the same time must not change a name another one uses.
- Passing values between steps that run at the same time: 'results is a channel', 'send total to results',
  'the next message from results', 'for each message in results:'.
- The same work for every item of a big list, using every core: 'for each photo in photos, at the same time:'
  (send answers to a channel; the steps can't change names from outside the loop) or
  'apply resize to each photo in photos at the same time' (a new list, in order). The average of a list of
  numbers: 'the average of scores'; all of them added up: 'the sum of scores'.
- Asking an AI from inside the program: 'ask the AI question and call it reply' (inside 'try to ...; if that
  fails:', since there may be no key or no internet). It needs the OPENROUTER_API_KEY setting.
- Tests that must not depend on real files, web pages or the AI: 'while testing, pretend the file notes.txt
  says "hi"', 'while testing, pretend the page at "https://..." says "..."', 'while testing, pretend the AI
  answers "Paris"'. They only work in 'alankar test'.
- Looking inside a program: 'show me the value of total' shows "total is 5"; 'pause here' pauses it in the
  debugger ('alankar debug') and does nothing otherwise. Don't add these unless asked to.
- A program with a window, buttons and boxes (an app, a form, a calculator, a till): first, at the left edge,
  'create a window called Shop, 400 by 300', then its controls top to bottom, each on its own row:
  'add a text box called amount', 'add a label called total showing "Total: 0"', 'add a button called buy
  showing "Buy"', 'add a list called basket', 'add a row of buttons showing "7", "8" and "9"' (side by side),
  'add a menu called file with save and quit'. Then the starting values, then the steps for what the person
  does: 'when buy is clicked:', 'when basket is chosen:', 'when amount is changed:', and for a row of buttons
  'when a button is clicked:' (the name 'button' is the text of the one clicked). Read and change what
  controls show with fields: 'amount's text', 'basket's choice', 'basket's items', 'set total's text to sum',
  'add "Tea" to basket', 'clear basket', 'close Shop'. A typed number: 'the number in amount's text' (inside
  'try to'). Such a program has no console: show results in a label, not with 'show' or 'ask'.
- A web page (an app in the browser): the same window program, built with 'alankar build for web'; the window
  is the page. Pages also have 'add a heading called title showing "Fresh bread"' and 'add a picture called
  hills showing "hills.jpg"' (the file next to the program). Parallax: 'when Shop is scrolled:' then 'set hills's
  offset to Shop's scroll times 0.5' (the picture moves at half speed). 'get the page at "/orders" and call it
  orders' (inside 'try to') asks the website the page came from, and 'send booking to the page at "/book" and
  call it answer' sends it a record (as JSON), for example an Alankar website serving the
  page's folder with 'serve a website on port 8000 from the folder shop_web'.
- A program for a board (an Arduino Uno, an ESP32, a Raspberry Pi Pico): name pins so it runs on any board:
  'turn the built-in light on', 'the temperature from the sensor on analogue input 1', 'the voltage on
  analogue input 2'; numbered pins only when asked ('turn pin 2 on', 'dim the light on pin 5 to 40 percent').
  What happens again and again goes at the left edge, after the other steps: 'every 500 milliseconds:',
  'when pin 4 goes low:' (a button), 'when a line comes in over serial:' (the name 'line'); never alongside
  'repeat forever:'. Send readings with 'send "..." over serial'; 'the free memory' is bytes free. Wi-Fi and Bluetooth only on an ESP32.
- A Python library, only when Alankar has nothing built in for the job (it runs at Python speed): at the top,
  'use the Python function median from statistics, which takes a list of decimal numbers and gives back a
  decimal number', then 'median of scores'. The kinds it can take and give back: a whole number, a decimal
  number, text, yes or no, a list of whole numbers (or decimal numbers, or text), or a Python value (anything
  else; the program keeps it, gives it back to Python, and 'show' writes it). A method of a value: 'use the
  Python method upper, which takes text and gives back text'. A Python name that is an Alankar word gets
  another: 'use the Python function list from builtins as letters, which ...'. Put each use inside 'try to ...;
  if that fails:' when Python may raise an error.
- A neural network (the AI pillar; never through Python): 'create a network called reader with layers of 784,
  128 and 10' (inputs, sizes in between, answers); data from 'the handwritten digits for training' (or 'for
  testing'), or 'a data set from rows and answers' (rows: a list of lists of numbers; answers: whole numbers
  from 0); 'train reader on training 5 times, showing progress'; 'the accuracy of reader on testing' (a
  percentage); 'ask reader about the picture "seven.png" and call it guess' or 'ask reader about numbers' (the
  answer is a whole number from 0); 'save reader to digits.net', 'load the network from digits.net and call it
  reader'; 'where networks run' is text. It runs on the graphics card when there is one. Put picture and file
  steps inside 'try to ...; if that fails:'.
- A game (the graphics and games pillar): 'create a game window showing "Coin Run", 960 by 540' at the left
  edge, then the program's setup steps, then 'every frame:' at the left edge with the steps for one frame (about
  60 a second) moved in below it; never a 'repeat forever:' loop for a game. Move things by a speed times 'the
  time since the last frame' (seconds), so they move as fast on any computer. 'the screen width' and 'the screen
  height' are whole numbers; 'close the game window' ends the game.
- Drawing a game, under 'every frame:' (later drawing on top; x across and y down from the top-left, in
  pixels): 'fill the screen with sky blue'; 'draw a rectangle 200 by 40 in dark green at 0, 500' and 'draw
  text "Score: " joined with score in white at 20, 20, size 32' (placed by their top-left corner); 'draw a
  circle of radius 12 in gold at x, y' (by its middle); 'draw a line from 0, 0 to 100, 50 in white'; 'draw the
  picture "tree.png" at 400, 300' (or '..., 64 by 64'). Colours: white, black, red, maroon, orange, gold,
  yellow, green, lime, dark green, sky blue, light blue, blue, dark blue, navy, purple, violet, pink, magenta,
  cyan, beige, brown, grey, light grey, dark grey; or text "#FF8800"; or 'the colour 255, 136, 0'.
- Sprites (a game's things, records of kind sprite): 'player is a sprite from "hero.png" at 100, 200', 'runner is
  a sprite from "runner.png" with 6 pictures at 0, 0' (pictures side by side, for 'animate'), 'coin is a sprite
  20 by 20 in gold at 300, 80' (a coloured box). Fields: x, y (top-left), width, height, x speed, y speed
  (pixels a second), hidden, standing, flipped, frame: 'change player's x speed to 200', 'player's y'. Make a
  list with 'coins is an empty list' and 'add ... to the end of coins'. Under 'every frame:': 'draw player'
  (or a list: 'draw coins'), 'animate runner at 8 pictures a second', 'hide coin', 'face player left'.
- Input in a game: at the left edge, 'when the space key is pressed:' (once a press; or 'is released:'), 'when
  the mouse is clicked:', 'when the controller's a button is pressed:', each with steps moved in below. Values:
  'the left key is down' (or 'is up'), 'the mouse x', 'the mouse y', 'the mouse is down', 'the controller's b
  button is down', 'the controller's left stick x' (-1 to 1). Keys: letters, numbers, space, enter, escape,
  tab, up, down, left, right, shift, control, alt, f1 to f12. Escape closes a game unless its steps use it.
- Collisions in a game: 'player touches coin' (yes or no: they overlap; either may be a list of sprites; hidden
  sprites touch nothing), so 'for each coin in coins:' then 'if player touches coin:' with 'hide coin' and 'add 1
  to score'; 'the mouse is over button'.
- Sound in a game: 'play the sound "coin.wav"' (once, at once), 'play the music "theme.ogg"' (over and over),
  'stop the music', 'set the volume to 50 percent'. The files are kept with the program.
- Physics in a game, under 'every frame:' in this order: 'apply gravity to player' (or 'apply gravity of 500 to
  ...'), 'move player' (by its x speed and y speed, pixels a second), then 'keep player out of platforms' (stops
  it; landing on top makes 'player's standing' yes) or 'bounce ball off paddle' (turns its speed round), and
  'keep player on the screen' or 'bounce ball off the edges'. Jump with 'if player's standing:' then 'change
  player's y speed to minus 600'. Negative numbers are written with 'minus', never '-'.
- Video and sound through FFmpeg (the media pillar; 'alankar install media'): 'clip is a video from
  "trailer.mp4"' (any format: MP4, MKV, WebM, MOV, ...), then 'play clip', 'pause clip', 'go forward 5 seconds in
  clip', 'go back 5 seconds in clip', 'go to 30 seconds in clip', and under 'every frame:' 'draw clip' (as big as
  fits in the window) or 'draw clip at 0, 0, 640 by 360'. Its fields: width, height (whole numbers), length,
  frame rate, position (decimals, seconds), has sound, playing, ended (yes or no), kept up to date as it plays.
  'play the video "intro.mp4"' plays a whole file (Space pauses, the arrows go 5 seconds back or forward) before
  the program goes on. 'save the frame at 2 seconds of clip to "frame.png"' and 'save the sound of clip to
  "sound.wav"' need no window. 'play the sound' and 'play the music' take any sound format through FFmpeg (M4A,
  AAC, Opus, the sound of a video). Not for the web yet.
- Algebra (the science and mathematics pillar): 'use the symbols x and y' makes each name an expression standing
  for itself, so 'f is x squared plus 3 times x minus 4' is an expression (shown x^2 + 3x - 4), worked on
  exactly with fractions and square roots: 'f factored' ((x - 1)(x + 4)), 'f expanded', 'f where x is 2' (an
  expression), 'the value of f where x is 0.5' (a decimal), 'the derivative of f' and 'the integral of f' (the
  whole sum after 'of'; 'with respect to x' if it has several symbols; 'from 0 to 1' for a definite integral),
  'the solutions of x squared is 2' (a list of expressions, smallest first; 'for y' picks the symbol). With an
  expression, angles are in radians: 'the sine of x radians'. 'f is g' asks if they are equal once multiplied out.
  Physics constants are decimals in SI units: 'the speed of light', 'the gravitational constant', 'the planck
  constant', 'the boltzmann constant', 'the avogadro constant', 'the elementary charge', 'the electron mass', ...
  Very big and small numbers: 6.674e-11.
- Astronomy: 'iss is a satellite from elements' (its two-line elements as text, two lines or three with a name
  first; or 'a satellite from line1 and line2'), 'here is a place at latitude 51.48 and longitude minus 0.12 and
  height 35' (degrees, metres). Times are text in UTC: "2026-12-02 18:04:31", "2026-12-02" or "now". 'where iss is
  at T' (latitude, longitude, height in km), 'where iss is in the sky from here at T' and 'where the sun is in the
  sky from here at T' (azimuth, elevation, distance, sunlit), 'the passes of iss over here from T1 to T2 above 10
  degrees' (a list of passes: rises, highest, sets as times; elevation, azimuth, rise azimuth, set azimuth;
  visible).
- Shapes (the design and 3D pillar, for 3D printing and CAD): 'part is a box 10 by 20 by 5 millimetres', 'a
  cylinder of radius 3 and height 10 millimetres' (or 'of diameter 6'), 'a sphere of radius 5 millimetres', 'a
  cone of radius 5 and height 10 millimetres' ('and top radius 2' for a cut-off cone), 'a cube of side 10
  millimetres'. Lengths are millimetres; a unit after a number changes it ('2 centimetres' is 20, '1 inch' is 25.4),
  and a unit at the end of a shape covers its lengths ('a box 1 by 2 by 3 centimetres'). A shape stands on the
  ground (z from 0 up) centred on x 0, y 0 (a shape's last length is one number or name, so 'a box 100 by 100 by 5
  minus pins' cuts pins from the box; a sum there goes in brackets: 'a sphere of radius (r plus 1)'); x is right, y away from you, z up. 'the volume of part' (cubic mm),
  'the surface area of part' (square mm), 'the width of part', 'the depth of part', 'the height of part' (mm, its
  size along x, y and z). 'show part' writes what it is and its size.
  Joining and cutting: 'plate plus post' (joined), 'plate minus peg' (cut away), 'the overlap of a and b'; as
  sentences that change a shape, 'join post to plate', 'cut peg from plate'. 'cut a hole of radius 3 through the
  top of plate' (all the way through, in the middle of that side; 'of diameter 6'; 'at 10, 5' says where: x and y
  for the top and bottom, x and z for the front and back, y and z for the left and right); 'cut a hole of radius 2
  and depth 4 into the top of plate' (from where it meets the shape). The sides are top, bottom, front (nearest
  you), back, left, right. 'round the edges of plate by 1 millimetre' (or 'the top edges', 'the bottom edges', 'the
  vertical edges'), 'bevel the top edges of plate by 0.5' (cut flat). A hole that misses, a radius too big, or a
  cut that leaves nothing stops the program, saying why.
  Moving: 'part moved up by 5' (down, left, right, forwards = away from you, backwards), 'part moved by 10, 0,
  2.5' (x, y, z), 'part rotated by 90 degrees around the z axis' (anticlockwise seen from above; around the line
  through 0, 0, 0), 'part scaled by 2', 'peg repeated 4 times 10 apart along x' (the gap is from one copy's start
  to the next), 'spoke repeated 6 times around the z axis'; as sentences, 'move part up by 5', 'move part by 1, 2,
  3', 'rotate part by 90 degrees around the z axis', 'scale part by 2'. These bind tightly like 'squared': 'the
  volume of a plus b' is the volume of a, plus b, so name a joined shape first. Copies that don't touch stay
  separate solids ('solids 42 by 2 by 2 millimetres').
  Files: 'save part as "part.stl"' (for any slicer), '"part.3mf"' (millimetres, the newer printing format) or
  '"part.step"' (the exact shape, for CAD programs); 'save part to ...' too. 'a shape from "part.step"' reads one
  back. 'the print check of part' (or 'of the file "part.stl"') is a record: watertight and ready (yes or no),
  problems (text, "none" when there are none), triangles, volume, width, depth, height; check it before printing:
  'if not check's ready, show check's problems'.
  Wings: 'root is a NACA 2412 aerofoil with a chord of 200 millimetres' is a flat outline (NACA four digits:
  camber %, where it is highest in tenths, thickness %; 0012 is symmetric), nose at 0, 0, 0, chord along x,
  facing along y. 'root extruded by 300' makes a straight wing along y; 'tip is a NACA 2412 aerofoil with a chord
  of 120 millimetres moved by 40, 600, 0' then 'wing is a loft from root to tip' makes a tapered, swept one.
  The volume of a flat outline is 0, and its surface area is its area.
  'show part in a window' shows it in 3D (drag to turn, wheel to zoom, right-drag to slide); the program waits
  until the window is closed. It needs 'alankar install games' too, and can't be used while a game window is open.
- The computer (the system and device pillar: readings of the computer the program runs on, Windows only, no
  administrator rights needed): 'the computer's processor' (a record: name, cores, threads, usage (%), speed (GHz,
  now), base speed (GHz), core usage (a list of %, one for each thread it runs at once)), 'the computer's memory'
  (total, used, free in GB, usage %), 'the computer's drives' (a list: name such as "C:", label, type ("SSD", "hard
  disk", "removable", ...), model, total and free in GB, usage %, read speed and write speed in MB a second),
  'the computer's battery' (present, plugged in, charging (yes or no), charge %, power in watts (more than 0
  charging, less than 0 running the computer), minutes left (0 when plugged in or not known), capacity, full
  capacity, design capacity (watt-hours), health %), 'the computer's network' (the adapter to the internet:
  connected, name, type ("Wi-Fi", "Ethernet", ...), link speed, download and upload (megabits a second), received
  and sent (GB)), 'the running programs' (a list, the most memory first: name, id, memory in MB, processor %).
  Usages and speeds are measured since the last reading of the same kind, so read them again each second (an
  'every second:' in a window, or a loop with 'wait 1 second'); the first reading takes a quarter of a second.
  'the graphics card' (the first NVIDIA one, through NVIDIA's driver; a program stops with a message where there
  is none, so check 'the length of the graphics cards' first if it may run elsewhere; 'the graphics cards' is a
  list of them all): name, driver, usage (%), memory activity (% of the time its memory is busy), temperature
  (degrees Celsius), memory total, memory used, memory free (GB), power, power limit (watts), clock speed, memory
  clock, highest clock (MHz), performance state (0 is the fastest, up to 15), limited by (text: what holds its
  speed back now: "nothing", "nothing to do" (idle), "power limit", "temperature", "power supply", "clock
  setting", "a reason NVIDIA doesn't name", ...).
  'the computer's temperatures' and 'the computer's fans' are lists of every one the computer has, read or not:
  name ("processor", "graphics card (...)", "drive C: (...)", "battery", "fan 1"), degrees (Celsius) or speed (% of
  its highest), readable (yes or no) and why (plain words saying why it can't be read, "" when it can). Many
  laptops give no processor temperature or fan speed to ordinary programs (only to the maker's own software or a
  kernel driver, which Alankar doesn't install), so check 'readable' and show 'why'. Nothing changes fans.
  'the computer's power plan' (text, "Balanced"), 'the computer's power plans' (a list of text), 'the computer's
  power mode' (Windows 11's: "best power efficiency", "balanced" or "best performance"), 'the priority of this
  program' (or 'of p', a running program, or of an id: "low", "below normal", "normal", "above normal", "high").
- Changing the computer: only in a program whose first line is 'allow hardware changes'. 'set the power plan to
  "Balanced"', 'set the power mode to best performance' (bare words), 'set the priority of this program to high'
  (or 'of p', a running program or its id; never realtime). Every change is put back when the program ends,
  however it ends, or at once with 'undo the hardware changes'. Nothing changes voltages, firmware or fans.
- Secrets (the security and encryption pillar, through libsodium; 'alankar install security' gets it; Windows
  only): never write a password in the program; ask for it ('ask "Password?" and call it password') or read it
  from the environment. Encrypting: 'secret is encrypt message with the password password' (text, safe to keep or
  send) and 'decrypt secret with the password password'; files: 'encrypt the file "notes.txt" with the password
  password' (writes notes.txt.locked) and 'decrypt the file "notes.txt.locked" with the password password' (writes
  notes.txt; 'to "other.txt"' chooses the name). A wrong password, or anything changed, is a failure: put decrypting
  inside 'try to ...; if that fails:'. Key pairs: 'keys is a new key pair', then 'keys's public key' (text, to
  share) and 'keys's private key' (never shown or written as it is: 'save keys's private key to "me.key" with the
  password password', later 'the private key from "me.key" with the password password'). For someone else:
  'encrypt message for ravi_key' (their public key, as text) and 'decrypt secret with keys's private key' (also
  'encrypt the file ... for ravi_key', 'decrypt the file ... with keys's private key'). Signing: 'signature is sign
  message with keys's private key' (or 'sign the file "report.pdf" with ...'); 'if the signature signature of
  message checks out with keys's public key:' (yes only if that exact message was signed by that key).
  Fingerprints: 'the SHA-256 of message', 'the SHA-256 of the file "setup.exe"' (64 hexadecimal letters and digits;
  also SHA-512); never MD5 or SHA-1 except to check an old file against an old fingerprint (they are broken).
  Storing passwords: keep 'protect password for storing', never the password; check one typed later with 'if the
  password typed matches stored:'. Random secrets (tokens, keys): 'a random key of 32 bytes' (hexadecimal), 'a
  random password of 20 letters'; never 'a random number' for a secret. Looking inside a built program (its
  functions, machine instructions, a plain-English outline) isn't a sentence a program uses: it is the commands
  'alankar functions app.exe', 'alankar instructions app.exe' and 'alankar outline app.exe', only for programs
  the person owns; never write a program that takes apart, unpacks or gets round another program's protections.
- Sounds (the signals pillar; Windows only; nothing to install): 'clip is a recording of 3 seconds from the
  microphone' (32,000 samples a second; it stays on, so the next recording carries on where this one stopped,
  until 'stop listening'; only record when the person running the program knows it listens), 'clip is a sound
  from "call.wav"' (a WAV file; for other formats use the media pillar's 'save the sound of ... to "x.wav"'). For
  tests, make sounds: 'a tone of 440 hertz for 2 seconds', 'a sweep from 500 to 4000 hertz for 1 second', 'a
  noise for 1 second', 'a silence for 1 second' (the first three may end 'at minus 20 decibels'; the usual is
  minus 12; write negative numbers with 'minus'). 'a joined with b' (one after the other), 'a plus b' (together),
  'a times 0.5' (quieter), 'the part of clip from 1 to 2.5 seconds'. A sound has length (seconds), rate and
  loudness (decibels below full scale: 0 is the loudest, silence is -120). 'the strongest frequency of clip'
  (hertz); 'the frequencies of clip' (a list of its peaks, strongest first: hertz, strength in decibels); 'the
  events in clip' (a list of the moments that stand out from the background: start, end, length, loudness,
  frequency). 'save clip to "clip.wav"'. A program that takes the next argument must use a name or brackets:
  'heard is the events in (a plus b)'. Reading a file that isn't a WAV file, or a microphone that is missing or
  blocked, is a failure: put it inside 'try to ...; if that fails:'. Naming what is heard ('alankar install
  signals' gets the BirdNET+ V3.0 model, Apache-2.0, run by ONNX Runtime): 'the birds in clip' (a list, by time,
  the likeliest first: name, scientific name, group, confidence (a percentage), start, end; clip is cut into 3
  second pieces), 'the sounds in clip' (also insects, frogs, mammals and other sounds: group is bird, insect,
  amphibian, mammal, fish, reptile, arachnid or other sound); either may end 'with at least 80 percent
  confidence' (the usual is 50). Its answers are likelihoods, not facts: say so to the person. A program that
  names sounds should show "Powered by BirdNET" (the model's makers ask for the credit) and must not be called
  BirdNET; never use it to listen to people secretly, or to find wildlife to harm.
- Heart signals (the healthcare pillar; Windows only; nothing to install, but a window or picture needs 'alankar
  install games'). EDUCATIONAL ONLY: it is not a medical device. Every program that uses it shows "Educational
  tool, not a medical device" by itself when it starts, and in every window and picture: never remove or hide that,
  never call a result a diagnosis, never tell the person they have (or haven't) a condition, and never write a
  program meant to decide anyone's care. Say "looks irregular", "an estimate", and suggest a doctor for real
  concerns. 'ecg is a heart signal from "100.hea"' (a WFDB record: .hea with its .dat, and the .atr marks if
  there; or an .edf file; the first lead is read; build the name first, 'file is "mitdb/" joined with record
  joined with ".hea"', then 'a heart signal from file'); 'a made up heart signal of 72 beats a minute for 30
  seconds' (add 'with an early beat every 6 beats'), for learning without real data. Fields: length (seconds),
  rate (samples a second), leads, lead (its name). 'the heart rate of ecg' (beats a minute, a decimal), 'the beats
  in ecg' (a list of beats: time, interval (seconds since the last), rate, width (milliseconds), irregular (yes or
  no), why ("early", "after a long pause", "an unusual shape", "wide", joined)), 'the irregular beats in ecg' (only
  those), 'the marked beats in ecg' (the recording's own marks: time, label such as "N" or "V", meaning), 'the part
  of ecg from 10 to 20 seconds', 'show ecg in a window' (the trace, live), 'save ecg to "trace.png"' (a picture of
  the trace, up to its first minute; only .png). Use only public sample data, with its licence and citation kept
  beside the program; never a real patient's records without their consent.
  Scans (DICOM, uncompressed): 'scan is a scan from "scans/head"' (a folder of DICOM files, or one file), 'a made up
  scan of 40 slices' (a test object), 'the sample scan' (a phantom CT, CC BY 4.0: it asks before downloading, then
  works offline; never download it any other way). Fields: slices, rows, columns, width, height, depth
  (millimetres), modality, description, low, high (its contrast). 'scan with lung contrast' (bone, soft tissue,
  brain), 'scan with contrast from minus 160 to 240', 'the value at 128, 128 on slice 20 of scan' (Hounsfield
  units for CT; pixels and slices count from 1; the slice is a whole number: 'the whole part of (n divided by
  2)'), 'the distance from 10, 20 to 110, 20 on scan' (millimetres), 'mark 120, 200 on slice 40 of scan as
  "label"', 'the marks on scan', 'save slice 40 of scan to "slice.png"', 'show scan in a window' (A shows its
  licence and citation). Records: in a healthcare program, or one that remembers patients, 'keep what is
  remembered' keeps them encrypted (a password from ALANKAR_RECORDS_PASSWORD, or asked for); keep it that way:
  never write ', unencrypted' for patients' details, and never print or log a password. The
  first run offers a recovery key (shown once, never stored); typed in place of a lost password it opens them
  and sets a new one. Never save the recovery key to a file.
- Pictures (the images and vision pillar; Windows only; needs 'alankar install games' for reading and saving, and
  'alankar install vision' to find faces, things or text). 'photo is a picture from "holiday.jpg"' (PNG, JPEG, BMP,
  GIF; a phone's photo is turned upright; build a path first: 'file is folder joined with "/" joined with name',
  then 'a picture from file'). Fields: width, height (pixels), file. Each change makes a new picture: 'photo
  resized to 640 by 480', 'photo scaled to 50 percent', 'photo cropped from 10, 20 to 200, 150' (pixels count from
  1 at the top left; both corners kept), 'photo rotated 90 degrees clockwise' (or anticlockwise; any angle),
  'photo flipped', 'photo flipped upside down', 'photo in grey', 'photo in sepia', 'photo blurred' (or 'blurred
  by 5'), 'photo sharpened', 'photo brightened by 20 percent', 'photo darkened by 20 percent', 'the edges in
  photo'; they can follow each other: 'photo scaled to 50 percent in grey'. 'save photo to "small.jpg"' (.png, .jpg,
  .jpeg or .bmp). 'the things in photo' (a list, surest first: name (80 everyday kinds such as person, dog, car,
  cup), x, y, width, height, confidence from 0 to 1), 'the text in photo' (the writing it reads, English letters,
  digits and punctuation, a line each), 'the faces in photo' (a list: x, y, width, height, confidence), 'photo with
  the faces blurred', 'photo with boxes around the faces' (or the things). FACES ARE ONLY FOUND AND COUNTED, NEVER
  RECOGNISED: Alankar has no way to tell who a person is, and you must never write a program that tries (matching
  faces against each other or against named photos, guessing a person's identity, age, sex, ethnicity or mood from
  their face, or tracking a particular person across pictures), not with Python, the AI pillar or anything else;
  say plainly that Alankar doesn't do that. Blur faces before sharing pictures of people who didn't agree to it.
  The models' answers are best guesses: say so. Reading a file that isn't a picture, or one that isn't there, is a
  failure: put it inside 'try to ...; if that fails:'. 'copy the file "a.jpg" to "sorted/a.jpg"' copies a file.
- Speech (the speech and language pillar; Windows only; 'alankar install speech' to hear or translate; reading
  aloud needs nothing). A sound is the signals pillar's: 'clip is a recording of 5 seconds from the microphone' or
  'clip is a sound from "note.wav"'. 'the words in clip' or 'clip turned into text' (what was said, as text, in English or
  Hindi, whichever it sounds more like; Hindi is always written in Devanagari), 'clip turned into Hindi text' or
  'clip turned into English text' (also 'the Hindi words in clip'; surer when the language is known), 'the
  language spoken in clip' ("English", "Hindi", ...; Urdu, which sounds the same, counts as Hindi). 'note translated into Hindi', 'note translated into English'
  (on this computer); any other language: 'note translated into French by the AI' (asks the AI, so it needs
  OPENROUTER_API_KEY and the internet; only write it when the program should use the AI). 'read note aloud' reads
  text aloud and waits ('read note aloud in Hindi'; Devanagari text is Hindi without saying so); 'the speech of note' is the
  same as a sound, to 'save ... to "note.wav"' or 'play'; 'play clip' plays a sound. Hindi aloud needs a Hindi
  Windows voice (Settings, Time & language, Speech, Add voices); without one the program says how to add it. 'the
  command in heard out of commands' is whichever command (a list of text) was said, or "" if none: match commands
  this way, not by comparing text exactly. 'the voices on this computer' lists Windows' voices. Recording from the
  microphone is private: say when it is listening ('show "Listening for 5 seconds..."'), record only what the
  program needs, and never send a recording or what was said anywhere unless the program is asked to. Hearing,
  translating and the voices are best guesses: say so where it matters, and let the person check what was written
  down.
- Documents (the documents and print pillar; Windows only; making PDFs needs nothing installed; reading and printing
  them needs 'alankar install documents'). 'report is a new document' (A4, upright; 'a new landscape document', 'a
  new document on letter paper', A5, A3, legal, 'a new document of 100 by 150 millimetres'); 'labels is a new sheet of
  3 by 7 labels' (each 'add' fills the next label; a list of text fills one label, a line for each item). Fill it with
  'add ... to report': text or a number (a paragraph), a list of text (bullets), a list of records (a table: a column
  for each field), a list of lists or a table (a table without headings), and the parts, which are only written in
  'add': 'the heading X', 'the subheading X', 'the text X', 'the bold text X' (any of them may end 'on the right' or
  'in the middle'), 'the table of entries, with the headings "Item", "Price"', 'the bar chart of sales, titled
  "Sales"' (also line and pie; sales is a table of names to numbers, a list of numbers, or a list of records),
  'the picture "logo.png" 40 millimetres wide', 'the footer X' (on every page; page numbers are added), 'a new page',
  'a line across'. Then 'save report to "report.pdf"' (the name must end .pdf). Hindi is written in Devanagari and
  comes out right. Write money in a table as text with 'with 2 decimal places', and use 'use exact decimals' for
  money. Don't call a list 'items' when a comma follows it (read as 'items 2 to 5 of ...'): call it entries.
  'the text of the PDF "a.pdf"' and 'the pages of the PDF "a.pdf"' read text; 'the printers on this computer', 'the
  default printer'. 'print the PDF "a.pdf"' (or 'on the printer "Office"', or 'to the file "copy.pdf"', which uses
  Microsoft Print to PDF) always asks the person first and prints only if they type yes: never try to get round that,
  and only write it when the program should offer to print.
- Time and scheduling (Windows only; nothing to install). Steps at set times are blocks written at the left edge,
  run after the program's other steps for as long as it runs: 'every day at 9am:', 'every Monday at 6pm:', 'every
  weekday at 8:30am:', 'every Saturday and Sunday at 10am:', 'on the third Monday of each month at 10am:' (first to
  fourth, or last), 'on the 15th of each month at 9am:', 'on 25 December 2026 at 8am:' (once), 'in 10 minutes:'
  (once; milliseconds, seconds, hours), 'every 5 seconds:' (repeats). A time is 9am, 9:30pm, 21:30, noon or
  midnight, or a name holding text like "9:30pm"; never a bare 9 (morning or evening?). Such a program can't also
  have a window, a game or a website. Adding ', even after a restart' before the colon keeps the schedule in Windows
  Task Scheduler, so it happens even when the program isn't running ('alankar schedules' lists them, 'alankar
  schedules remove NAME' removes them, 'cancel this program's schedules' does it from the program). Those steps run
  on their own with no window: they can't use the program's other names (keep what they need in a file and read it
  there), and can't 'show' or 'ask': use 'show a notification "Time for a walk"' (or '... titled "Reminder"'). Each
  normal run makes the schedules again (and removes ones the program no longer has). 'the third Monday of the month
  of d' is a date. Calendars: 'the appointments in the calendar "work.ics"' (as written; add 'from d1 to d2' to get
  every time on those days, repeats worked out, in this computer's time zone), 'an appointment "Dentist" on 15 March
  2027 at 9:30am for 1 hour' (no time: all day; 'for 3 days'; then ', at the place "Clinic"', ', with the notes
  "..."', ', every week' / 'every 2 weeks' / 'every weekday' / 'every week on Monday and Thursday' / 'every month
  on the third Monday' / 'every month on the 15th' / 'every year', with ', 10 times' or ', until 1 June 2027').
  An appointment's fields: name, day, starts, ends (text "09:30", "" for all day), last day, place, notes, repeats.
  Make a list with 'diary is a list of a' and 'add ... to the end of diary'; 'save diary to "diary.ics"'.
- Automation (Windows only; nothing to install). Changing files: 'plan these changes:' (or ', keeping the undo in
  "tidy.undo":', else "changes.undo") is a block whose file sentences only add to a plan: 'move the file F to
  "Pictures/"' (ending with / or an existing or planned folder: into it, keeping its name), 'rename the file F to
  "new name"', 'copy the file F to G', 'delete the file F' (to the Recycle Bin), 'make the folder F'. Move and
  rename are only allowed inside a plan; 'write ... to the file', 'delete ... permanently' and ', replacing it'
  aren't allowed inside one. At the end the whole plan
  is shown, the person is asked, and only yes carries it out; nothing is ever overwritten (a clash becomes
  "a (2).jpg"). 'undo the changes in "tidy.undo"' shows, asks, and puts it all back. Taught sentences can't see the
  program's names, so work out what each file needs inside the plan's loop. Other programs, through Windows' UI
  Automation: 'open the program "notepad" and call it editor' or 'w is the window titled "Order form"'; 'type
  "Hello" into editor', 'type "Asha" into the box "Name" of form' (a box by its label), 'fill in form with details'
  (a table of box names to text), 'click "Save" in editor', 'press "ctrl+s" in editor', 'close the program window
  editor'; values 'the text showing in editor', 'the text in the box "Total" of form', 'the controls in form' (to
  find names). Every click, and every key that could change or send something, asks the person first ('all'
  agrees for the rest of the run). These are refused, and must never be worked round: web browsers, web pages and
  links (never act on websites), password and other secret boxes (the person types those), and the Windows key.
- Sound and music (Windows only; nothing to install). Sounds are the signals pillar's: 'a note "A4" for 2 beats'
  (or 'for 0.5 seconds'; "C4" is middle C, "C#5", "Bb3"), 'a chord "C major" for 1 beat' ("Am", "G7", "Fmaj7",
  "Dm7", "Bdim", "Esus4", "C5"), 'a tune "E4 G4 C5:2 | - A4:1/2 [C major]:4"' (notes with spaces; ':' and beats,
  usually 1; - a rest; notes or a chord's name in [ ] together; | changes nothing), 'a rhythm "k.h.s.h."' (each
  letter or dot half a beat: k kick, s snare, h hi-hat, c clap, x the drum named, a capital harder, . rest). Each
  may end 'on the piano' (organ, flute, guitar, bell, plain; a rhythm's drum, snare, hihat, clap) and 'at 100 beats
  a minute' (usually 120). Mix with 'plus', one after another with 'joined with', quieter with 'times 0.5', 'clip
  faded in over 1 second' / 'faded out over 2 seconds', 'play clip', 'save clip to "tune.wav"'. Hearing: 'the pitch
  of clip' (hertz, note, cents; note "" if none), 'the notes in clip' (a melody's: note, hertz, start, length; a
  chord has no single note), 'the tempo of clip' (beats a minute, 0 if no steady beat), 'the note of 440 hertz',
  'the frequency of the note "A4"'. Put "'s" only after a name: 'p is the pitch of clip' then 'p's note'. To hear
  singing or an instrument, record with 'a raw recording of 0.5 seconds from the microphone' (Windows' clean-up
  for voices fades a held note out; plain 'a recording' is for speech). The microphone must be used only after
  asking the person, and nothing heard should be saved unless they want it.
- Maps and places (Windows only). 'a place "Home" at latitude 51.5 and longitude minus 0.12' (latitude -90 to 90,
  longitude -180 to 180, west and south are minus); 'the place "Paris"' (a town or city in the map data, the
  biggest of that name; "Paris, France" or "Portland, US" to choose); 'the distance from a to b' (kilometres over
  the globe, WGS-84; '... in miles'); 'the route from a to b' (by road: start, end, kilometres, description,
  points); 'the places in "walk.gpx"' and 'the route in "walk.gpx"' (GPX or GeoJSON); 'save trip to "trip.gpx"'
  (.gpx, .geojson, or .png for a picture of the map), 'show trip in a window' (a map: drag, wheel, R, Esc; the
  program waits until it is closed); both take a place, a list of places or a route. A place has latitude,
  longitude, height and name. Finding places by name and routes need 'alankar install maps' (Natural Earth, public
  domain): its roads are major roads only, so always show a route's description ("about 420 km by major roads"),
  which says it is approximate, rather than its kilometres alone, and never call it exact. A route fails when no
  road joins the places (an island, the sea): use 'try to ...; if that fails:'. Nothing is sent over the network;
  never send someone's location anywhere unless the program asks them first.
- The cloud (Amazon S3 and AWS Lambda; Windows only, through the AWS profile "alankar", which docs/cloud.md sets
  up). 'notes is a cloud copy of "notes.txt"' puts a file in Alankar's cloud storage (a cloud file: name, size,
  address "s3://..."); 'the cloud files' lists them; 'save notes to "copy.txt"' fetches one. 'counter is a cloud
  function from "word_count.alk"' makes an Alankar program, written out as a .alk file next to this one, a cloud
  function (name, program, address); in that program 'item 1 of the words typed after the program's name' is the
  text it is given, and what it shows is the result. 'the result of counter on notes' runs it in the cloud on a
  cloud file, 'the result of counter on "some text"' on text. 'everything Alankar made in the cloud' is a list of
  text, one line for each thing; 'clean up the cloud' deletes it all. Each of these asks the person before making
  or deleting anything (the program's own 'ask', yes to go ahead): never try to skip or answer the question for
  them. A program that makes things in the cloud should end with 'clean up the cloud' unless the person wants to
  keep them. Never put a password, key or secret in a program or a cloud file.
- Robots (the robotics pillar; built for Windows the robot is simulated, nothing to install; 'alankar build for
  esp32' drives a real one): 'use the robot "rover"' first, at the left edge (built in: "rover" with wheels, a
  distance sensor, three line sensors and a camera; "camera rover" (an ESP32-CAM); "arm" (base, shoulder, elbow);
  "balancer" (two wheels); or a .toml file next to the program, copied from alankar/robots/rover.toml). Then, for
  the simulator only, 'simulate the world "wall"' ("empty", "wall" 1.5 metres ahead, "oval track" with a line,
  "red ball", "flat") and 'show the simulation' (3D, in real time; needs 'alankar install games'). Wheels: 'move
  forward 2 metres' (or centimetres; 'at half speed', 'at quarter speed', 'at full speed', 'at 30 percent speed';
  the usual is half), 'move backward ...', 'turn left 90 degrees', 'turn right ...', 'drive forward' (keeps
  going), 'spin left', 'turn motor A forward at half speed' (A left, B right), 'stop motor A', 'stop the motors'.
  Sensors: 'read the distance sensor' (gives distance, centimetres; '... and call it gap'), 'the distance sensor's
  reading', 'follow the line' (one step: put it in a loop) or 'follow the line for 20 seconds', 'the line is
  seen', 'find the red ball in the camera' then 'the red ball was found', 'the red ball's direction' (degrees to
  the right), 'the red ball's size' (percent of the picture's width), 'drive towards the red ball at half speed'
  (a strong colour: red, green, blue, yellow, orange, purple; not white, black or grey). Where it thinks it is:
  'the robot's x', 'y' (metres from its start, forward and left), 'heading' (degrees, left is positive), 'speed',
  'tilt', 'left wheel', 'clock', 'missed deadlines'; 'the robot's true x' (and y, heading, tilt) is the
  simulator's own: never on a board. An arm: 'move the hand to 20, 0, 15' (centimetres forward, left, up; the
  joint angles are worked out), 'move the arm to 90 degrees' (the base), 'move the elbow to minus 30 degrees',
  'the hand's x', 'the shoulder's angle'; a point it can't reach stops the program, saying its reach (or put it in
  'try to ...; if that fails:'). A balancer: 'hold the robot level' (from then on it balances, and still moves).
  'when something is closer than 10 centimetres:' (or 'further than'), at the left edge or in a group of steps,
  with its steps below: checked every 10 milliseconds while later steps in that group take time, once each time
  it becomes true. Loops that drive: 'repeat forever:' with 'this must run every 10 milliseconds' as their first
  step, and 'stop' to leave. On a board, 'with 2 decimal places' isn't available: use '(x rounded to 2 decimal
  places)', and wrap what only a computer has ('the words typed after the program's name') in 'if building for
  windows:'. Never write a robot program meant to hurt people or animals or to get round a machine's safety stops.
- 'alankar build for web' makes a game a page too (a canvas; its pictures and sounds, named as text in the
  program, are held in the page). It needs a recent Chrome, Edge or Firefox.
- 'alankar build for bare metal' (Alankar OS) makes a program with no operating system under it: a UEFI program a
  PC's firmware starts directly, tried in a virtual machine with 'alankar run for bare metal'. It has the screen
  (text only: English and Western European letters), the keyboard, the clock and its own memory, and nothing else:
  no files, internet, windows, other programs, channels or 'meanwhile', words typed after the program's name, C
  functions or Python, and no other pillar. For a program also built for another computer, put those parts inside
  'if building for windows:' and the bare-metal parts inside 'if building for bare metal:'.
- Keys one at a time (anywhere but a board): 'key is the next key pressed' waits for a key and gives the letter
  ("a", "é") or the key's name ("enter", "backspace", "tab", "escape", "up", "down", "left", "right", "home", "end",
  "page up", "page down", "insert", "delete", "f1" to "f12"; the space bar is " "), showing nothing; 'show key
  without a new line' shows it and stays on the line; 'rub out the last letter shown' takes one back.
  On bare metal, 'the free memory' and 'the used memory' are bytes free and in use in Alankar OS's 64 MB, and
  'do these at the same time:' runs its steps taking turns (at each wait, key and shown line). Only on bare metal:
  'restart the computer' and 'switch the computer off' (refused anywhere else).
- A website (the web pillar): 'serve a website on port 8000' at the left edge (add 'from the folder site' to
  serve the files in that folder too; only this computer can reach it unless the description asks for other
  computers, then end it with 'to the whole network'), then the program's setup, then, each at the left edge with its steps
  moved in below, 'when someone asks for /orders:' (a browser opening an address) or 'when someone sends a form
  to /book:' (a form, or JSON, sent there). Addresses are written as they are, starting with /: /, /orders. Each
  such group of steps ends with a reply: 'reply with "<h1>Hello</h1>"' (text starting with < is a page), 'reply
  with every order' (a record, list or table is sent as JSON), 'reply with "No such room", status 404', 'reply by
  going to /orders' (after a form is sent), 'reply with the file logo.png', or 'reply with the page rooms.html'.
  Inside, "the form's guest" is the text sent for guest ("" if none; from the form, the address after ?, or
  JSON), turned into a number with 'the number in the form's nights' (inside 'try to'); "request's path" and
  "request's method" say what was asked. A name given in one address's steps is the program's own, shared by every
  address: give it the same kind of value everywhere (or use another name). In a website's steps, and in a program
  that keeps what is remembered, 'every booking' may come before the 'remember' that says what a booking holds. Never build HTML with values joined in: put the page in a file next
  to the program, where {{ guest's name }} fills in a value (made safe), {{ for each room in rooms }} ...
  {{ end }} repeats, and {{ if ... }} ... {{ otherwise }} ... {{ end }} chooses. Requests are answered one at a
  time; a mistake answers that request with an error page and the website carries on.
- Live connections (a chat, live scores: messages both ways at any time). A website answers them with 'when a
  message arrives at /chat:' at the left edge; inside, 'message' is the text that came and 'connection' the one
  it came on: 'send "Welcome" to connection', 'send message to everyone at /chat'. A program (or a page) opens
  one with 'open a live connection to "ws://localhost:8000/chat" and call it chat' (in a page, "/chat" is
  enough; inside 'try to'), sends with 'send "hi" to chat', closes it with 'close chat', and handles what comes
  with 'when a message arrives from chat:' at the left edge (the text is 'message'). Messages are text: send a
  list or record as 'x as JSON'.

The sentences:

{language_guide(table)}

Maths and joining, inside any value:

{maths_guide()}

{games_section()}

Reply with the complete program only, inside one ```alankar code block, and nothing else.
If the request truly cannot be done with these sentences, reply with one line starting with
"{CANNOT}" followed by a short, friendly explanation of what Alankar can't do yet."""


@dataclass
class WriteResult:
    program: str                      # the final program text, ending with a newline
    attempts: int                     # how many times the AI was asked
    clean: bool                       # True if the compiler found no mistakes
    problems: list[str] = field(default_factory=list)  # mistakes left, if not clean


def extract_program(reply: str) -> str:
    """The code from the AI's reply: the first fenced block if there is one, else the whole reply."""
    fenced = re.search(r"```[^\n`]*\n(.*?)```", reply, flags=re.DOTALL)
    text = fenced.group(1) if fenced else reply
    lines = [line.rstrip() for line in textwrap.dedent(text).strip("\n").splitlines()]
    return "\n".join(lines).strip("\n") + "\n"


def write_program(description: str, *, attempts: int = 4, model: str = DEFAULT_MODEL,
                  ask: Chat | None = None, progress: Callable[[str], None] | None = None,
                  small_model: bool = False, pictures: list | None = None) -> WriteResult:
    """Ask the AI for a program, check it with the compiler, and have it fix any mistakes.

    small_model (a model on the person's own computer): the short guide (compact.py) instead of the full one, and
    each round of fixing sends only the latest program and its mistakes, so the conversation never outgrows the
    model's memory and every round costs about the same time.
    pictures (pictures.py): go with the request, so they are in every round (the request is always kept)."""
    description = description.strip()
    if not description:
        raise AIError("Describe the program you want, for example: alankar write \"say hello to the world\".")
    ask = ask or (lambda messages: chat(messages, model))
    say = progress or (lambda _message: None)

    if small_model:
        from .compact import compact_guide
        guide = compact_guide(description)
    else:
        guide = system_prompt()
    messages = [
        {"role": "system", "content": guide},
        {"role": "user", "content": f"Write an Alankar program that does this:\n{description}"},
    ]
    if pictures:
        messages[-1]["pictures"] = list(pictures)
    opening = len(messages)
    program, problems = "", []
    labels_asked = warnings_sent = False
    for attempt in range(1, attempts + 1):
        if attempt == 1:
            say("Asking the AI to write the program...")
        elif problems:   # (after a request for labels, that message has already been said)
            say(f"Asking the AI to fix {len(problems)} mistake{'s' if len(problems) != 1 else ''} "
                f"(try {attempt} of {attempts})...")
        reply = ask(messages)
        if reply.strip().upper().startswith(CANNOT):
            raise AIError("The AI says this can't be written in Alankar yet: " + reply.strip()[len(CANNOT):].strip())
        program = extract_program(reply)
        hints: list[str] = []
        if not program.strip():
            problems = ["The reply had no program in it."]
        else:
            analysis = analyse(program)
            problems = [str(p) for p in analysis.problems]
            hints = (feedback_hints(program, analysis.problems, fenced=bool(re.search(r"```", reply)))
                     if analysis.problems else [])
            if not problems and attempt < attempts and not warnings_sent:
                problems = [f"Warning: {w}" for w in analysis.warnings]  # likely mistakes, sent back once
                warnings_sent = bool(problems)
        if not problems:
            unlabelled = [] if labels_asked or attempt == attempts else unlabelled_shows(program)
            if not unlabelled:
                return WriteResult(program, attempt, True)
            labels_asked = True  # ask once: a clean program that shows bare numbers gets a chance to label them
            say("Asking the AI to label what the program shows...")
            if small_model:
                del messages[opening:]
            messages += [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": "The program works, but these lines show a value without saying what it is:\n"
                                            + "\n".join(f"- {line}" for line in unlabelled)
                                            + "\nLabel each one, for example: show \"Total: \" joined with total. "
                                              "Send the whole program, in one ```alankar code block."},
            ]
            continue
        if small_model:
            # Only the latest program (as code, without the reply's other words) and its mistakes: earlier rounds
            # are already fixed, and a small model's memory is short.
            del messages[opening:]
            reply = f"```alankar\n{program}```" if program.strip() else reply
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": "The Alankar compiler found these mistakes:\n"
                                        + "\n".join(f"- {p}" for p in problems)
                                        + "".join(f"\n{h}" for h in hints)
                                        + "\nFix them, changing only the lines they need and leaving every other "
                                          "line as it is, and send the whole corrected program, in one ```alankar "
                                          "code block."},
        ]
    return WriteResult(program, attempts, False, problems)


def feedback_hints(program: str, problems, fenced: bool) -> list[str]:
    """What helps a model fix its mistakes, beyond the checker's own words: examples of the sentence a line it
    didn't get right seems to start, and, if the reply wasn't in a code block, that its explanation became code."""
    from .compact import hints_for
    lines = program.splitlines()
    hints: list[str] = []
    for problem in problems:
        number = getattr(problem, "line", 0)
        if isinstance(number, int) and 0 < number <= len(lines) and "recognise" in str(problem):
            hint = hints_for(lines[number - 1])
            if hint and hint not in hints:
                hints.append(hint)
    if not fenced:
        hints.append("Your reply wasn't inside one ```alankar code block, so every line of it, explanations "
                     "included, was read as Alankar. Send only the program, inside the block.")
    return hints


def unlabelled_shows(program: str) -> list[str]:
    """Lines that show a number or yes/no on its own, with no words to say what it is."""
    found: list[str] = []

    def has_text(expr) -> bool:
        if isinstance(expr, TextLiteral):
            return True
        return any(has_text(v) for v in vars(expr).values() if hasattr(v, "line") and hasattr(v, "span"))

    def walk(sentences) -> None:
        for sentence in sentences:
            if isinstance(sentence, Show):
                value = sentence.value
                if value.kind in (Kind.WHOLE, Kind.DECIMAL, Kind.YES_NO) and not has_text(value):
                    found.append(sentence.line.text)
            for inner in ("body", "otherwise"):
                walk(getattr(sentence, inner, None) or [])
            if hasattr(sentence, "attempt"):
                walk([sentence.attempt])

    walk(analyse(program).program.sentences)
    return found


def file_name_for(description: str) -> str:
    """A short file name from the description: 'Say hello to the world' -> 'say_hello_world.alk'."""
    small = {"a", "an", "the", "to", "of", "and", "that", "which", "program", "write", "me", "please", "for"}
    words = [w for w in re.findall(r"[a-z0-9]+", description.lower()) if w not in small]
    return "_".join(words[:4] or ["program"]) + ".alk"

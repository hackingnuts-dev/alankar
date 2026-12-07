"""Reader: values, including maths.

A value is quoted text, a number, a name, or maths built from them:

    price times 2
    (a plus b) divided by 2
    the sum of a and b
    the remainder of number divided by 2
    "Hello, " joined with name

and conditions, which are yes or no:

    age is at least 18
    x is more than 1 and x is less than 5
    not done

Normal maths order: times and divided by are worked out before plus and
minus, then joined with, then comparisons (is, is more than, ...), then
not, and, or. Round brackets go first.
"""

from __future__ import annotations

import contextvars
from dataclasses import dataclass

from ..errors import AlankarError, Fix
from .lexer import SourceLine, Token, TokenKind
from .design import DESIGN_WORDS, design_after
from .vision import VISION_WORDS, vision_after
from .speech import SPEECH_WORDS, speech_after
from .tree import (NextKey, CopyOf, GameValue, AiValue, BoardPin, FreeMemory, PinReading, PinIsOn, TARGETS, BuildingFor, CCall, ListTotal, ChannelLiteral, NextMessage, AsHuge, MatrixLiteral, Imaginary, ComplexPart, Matches, FolderFiles, PathExists, Bytes, TypedWords, Setting, InBase, OrIfNothing, OptionLiteral, SentenceRef, Take, KindOf, FieldsOf, BinaryOp, Call, ChoiceLiteral, Choose, WholePart, KeysOf, Lookup, TableLiteral, SetLiteral, Slice, Every, Sort, Position, BuildList, CountEach, MathsFunction, Round, DateLiteral, DateNow, DatePart, Days, AsJson,
                   DaysBetween, RandomItem, RandomWhole, Compare, DecimalPlaces, Expr, NumberIn, Replace, Split, TextChange, FieldRef, RecordLiteral, Item, Length, ListLiteral, Logic, Negate, NameRef, Not, NothingLiteral,
                   NumberLiteral, TextLiteral,
                   YesNoLiteral)



# Words that go between two values ('a plus b'), or after one ('items sorted'): after 'a', 'item' or 'items',
# they show the word is a name, not the start of 'a person with ...' or 'item 2 of ...'.
_NOT_A_FIELD = {"not", "the", "it", "every", "nothing", "yes", "no", "a", "an"}  # (after 'whose ... and')
_GOES_BETWEEN = {"plus", "minus", "times", "divided", "joined", "is", "and", "or", "rounded", "sorted", "to",
                 "squared", "cubed", "in", "with", "as", "if", "otherwise", "for", "whose", "mod", "expanded",
                 "factored", "where", "moved", "rotated", "scaled", "repeated"}

_TAUGHT_INDEX: dict = {}


def _taught_starting_with(taught: dict, first: str | None) -> list:
    """The taught sentences whose first word is `first`, longest first. (Finding them by sorting every taught
    sentence for every value read made a program with hundreds of taught sentences slow to read.)"""
    if first is None or not taught:
        return []
    key = len(taught)  # (sentences are only ever added while a program is read)
    same = _TAUGHT_INDEX.get("taught") is taught and _TAUGHT_INDEX.get("key") == key
    index = _TAUGHT_INDEX.get("index") if same else None
    if index is None:
        index = {}
        for words in sorted(taught, key=len, reverse=True):
            index.setdefault(words[0], []).append(words)
        _TAUGHT_INDEX.update(taught=taught, key=key, index=index)
    return [words for words in index.get(first, ()) if words in taught]


@dataclass(frozen=True)
class OperatorHelp:
    written: str   # how it is written, e.g. "a divided by b"
    meaning: str
    example: str


# What values can say: used by the editor (hover, colouring) and to teach the AI.
OPERATORS = (
    OperatorHelp("a plus b", "Adds two numbers.", "show 2 plus 3"),
    OperatorHelp("a minus b", "Takes the second number away from the first. 'minus 5' on its own is negative five.",
                 "show 10 minus 4"),
    OperatorHelp("a times b", "Multiplies two numbers.", "show price times 2"),
    OperatorHelp("a divided by b", "Divides the first number by the second. The answer is a decimal number "
                 "(7 divided by 2 is 3.5). Dividing by zero stops the program with a message.", "show 7 divided by 2"),
    OperatorHelp("a to the power of b", "Multiplies a by itself b times: 2 to the power of 10 is 1024. "
                 "Worked out before times and plus.", "show 2 to the power of 10"),
    OperatorHelp("a squared", "a times a. 'a cubed' is a times a times a.", "show 5 squared"),
    OperatorHelp("the whole part of a divided by b", "Divides and keeps only the whole number: the whole part "
                 "of 7 divided by 2 is 3. 'the whole part of' any decimal drops what comes after the point.",
                 "show the whole part of 7 divided by 2"),
    OperatorHelp("the sum of a and b", "Adds two values.", "show the sum of a and b"),
    OperatorHelp("the remainder of a divided by b", "What is left over after dividing a by b.",
                 "show the remainder of 7 divided by 2"),
    OperatorHelp("a joined with b", "Puts two values together as text. Numbers are turned into text first.",
                 'show "Hello, " joined with name'),
    OperatorHelp("a is b", "Yes if the two values are the same, otherwise no. 'a is not b' is the opposite.",
                 "if answer is 42:"),
    OperatorHelp("a is more than b", "Yes if a is bigger. Also: is less than, is at least, is at most. "
                 "Text is compared in alphabetical order.", "if age is at least 18:"),
    OperatorHelp("a is in b", "Yes if the list b has a among its items (or the text b has the text a in it). "
                 "'a is not in b' is the opposite.", "if 85 is in scores:"),
    OperatorHelp("a and b", "Yes only if both are yes. If a is no, b is not worked out at all.",
                 "if age is at least 18 and age is at most 60:"),
    OperatorHelp("a or b", "Yes if either is yes. If a is yes, b is not worked out at all.",
                 "if day is 6 or day is 7:"),
    OperatorHelp("not a", "Turns yes into no, and no into yes.", "if not finished:"),
    OperatorHelp("yes, no", "The two yes-or-no values. true and false mean the same.", "finished is no"),
    OperatorHelp("a table of \"pen\" to 15, \"book\" to 120", "A table looks a value up by a key. 'an empty "
                 "table' starts one. 'prices for \"pen\"' is the value for a key (it fails if there is none); "
                 "'set prices for \"pen\" to 20' changes or adds one; 'the keys of prices' and 'the values of "
                 "prices' are lists.", 'prices is a table of "pen" to 15, "book" to 120'),
    OperatorHelp("a set of \"red\", \"blue\"", "A set holds each item once: repeats are left out. 'an empty set' "
                 "starts one; 'add \"green\" to colours' adds an item (if it isn't there already).",
                 'colours is a set of "red", "blue", "red"'),
    OperatorHelp("a list of 70, 85, 90", "A list holds many values of one kind, in order. 'an empty list' starts "
                 "one with nothing in it.", "scores is a list of 70, 85, 90"),
    OperatorHelp("the length of scores", "How many items a list has (or how many letters a text has).",
                 "show the length of scores"),
    OperatorHelp("item 2 of scores", "One item of a list, counting from 1.", "show item 1 of scores"),
    OperatorHelp("a person with name \"Asha\" and age 20", "A record: one value with named parts (fields). "
                 "Every person has the same fields.", 'student is a person with name "Asha" and age 20'),
    OperatorHelp("student's name", "One field of a record. It can be changed like a name: "
                 "'change student's name to \"Asha R\"', 'add 1 to student's age'.", "show student's name"),
    OperatorHelp("x in capitals", "The text with every letter made a capital. 'x in small letters' does the "
                 "opposite. (English letters, for now.)", 'show name in capitals'),
    OperatorHelp("x without the spaces around it", "The text without spaces at its start and end.",
                 'show answer without the spaces around it'),
    OperatorHelp("x with \"a\" replaced by \"b\"", "The text with every \"a\" changed to \"b\".",
                 'show line with "," replaced by ";"'),
    OperatorHelp("x with 2 decimal places", "A number as text, rounded to that many decimal places: "
                 "3.5 with 2 decimal places is 3.50.", 'show "Total: " joined with total with 2 decimal places'),
    OperatorHelp("split x by commas", "A list of the pieces of a text. Also: by spaces (the words), by lines, "
                 "or by any text.", "parts is split line by commas"),
    OperatorHelp("the number in x", "The number a text holds: the number in \"42\" is 42. Fails (see "
                 "'try to') if the text isn't a number.", 'age is the number in answer'),
    OperatorHelp("a random whole number from 1 to 6", "A whole number picked by chance; both ends can "
                 "come up.", "roll is a random whole number from 1 to 6"),
    OperatorHelp("a random item of scores", "One item of a list, picked by chance.",
                 "show a random item of names"),
    OperatorHelp("a if condition, otherwise b", "a when the condition is yes, b when it is no. Only that one "
                 "is worked out.", 'label is "adult" if age is at least 18, otherwise "minor"'),
    OperatorHelp("items 2 to 3 of scores", "A new list of some items of a list, counting from 1 (both ends "
                 "included).", "show items 1 to 3 of scores"),
    OperatorHelp("every score in scores that is more than 50", "A new list of the items for which it is true. "
                 "For records: 'every student in class whose marks are more than 80 and paid is yes' (each field "
                 "named on its own). Without 'in', the records remembered with 'remember'.", "show every score in scores that is more than 50"),
    OperatorHelp("scores sorted from smallest to largest", "A sorted copy of a list ('from largest to smallest' "
                 "for the other way). Records: 'sorted by name'.", "show every student whose marks are more than 80, sorted by name"),
    OperatorHelp("take the first item from queue", "The first item of a list, which is also taken out of it "
                 "(a queue). Also: take the last item from (a stack), take the smallest item from and take the "
                 "largest item from (a priority queue; for records, add 'by' and a field). An empty list stops "
                 "the program with a message. 'the first item of' and 'the last item of' look without taking.",
                 "next is take the first item from queue"),
    OperatorHelp("the position of x in scores", "Where x first is in the list, counting from 1; 0 if it isn't "
                 "there.", "show the position of 85 in scores"),
    OperatorHelp("a list of x times 2 for each x in numbers", "A new list with one item worked out from each "
                 "item of another list.", "squares is a list of n times n for each n in numbers"),
    OperatorHelp("count each word in words", "A table from each different item of a list to how many times it "
                 "is there: a: 2, b: 1.", "show count each word in words"),
    OperatorHelp("the square root of x", "Also: the sine / cosine / tangent of x (in degrees; add 'radians' for "
                 "radians), the logarithm of x (base 10), the natural logarithm of x, the absolute value of x.",
                 "show the square root of 16"),
    OperatorHelp("the derivative of f", "Algebra (after 'use the symbols x and y'): the derivative of an "
                 "expression, exactly: the derivative of x cubed plus 2 times x is 3x^2 + 2. Add 'with respect to x' "
                 "when it has several symbols. Angles are in radians: 'the sine of x radians'.",
                 "show the derivative of x cubed plus 2 times x"),
    OperatorHelp("the integral of f from 0 to 1", "Algebra: the integral of an expression, exactly where a rule "
                 "fits (the integral of x squared is x^3/3; no '+ C'); between two limits it is exact if it can be "
                 "(-13/6), otherwise worked out as a decimal.", "show the integral of x squared from 0 to 1"),
    OperatorHelp("the solutions of x squared is 2", "Algebra: a list of the real solutions of an equation (or of "
                 "an expression, meaning it is 0), smallest first: exact fractions and square roots (-sqrt(2), "
                 "sqrt(2)), or decimals when there is no exact form. 'for y' says which symbol to solve for.",
                 "show the solutions of x squared minus 5 times x plus 6"),
    OperatorHelp("f factored", "Algebra: an expression with its brackets put in: x^2 + 3x - 4 factored is (x - 1)(x "
                 "+ 4). 'f expanded' multiplies them out. 'f where x is 2' puts a value in for a symbol (an "
                 "expression or a number); 'the value of f where x is 2' is it as a decimal number.",
                 "show x squared plus 3 times x minus 4 factored"),
    OperatorHelp("the speed of light", "A physics constant, a decimal number in SI units (CODATA 2022): also the "
                 "gravitational constant, the planck constant, the reduced planck constant, the boltzmann constant, "
                 "the avogadro constant, the gas constant, the elementary charge, the electron mass, the proton mass, "
                 "the neutron mass, the stefan boltzmann constant, the vacuum permittivity, the vacuum permeability, "
                 "the fine structure constant, the standard gravity, the astronomical unit, the light year. Very big "
                 "and small numbers can be written 6.674e-11.", "show the speed of light times 2"),
    OperatorHelp("a satellite from tle", "A satellite, from its two-line elements (two lines, or three with its "
                 "name first, as Celestrak gives them), followed with SGP4. 'a satellite from line1 and line2' takes "
                 "the lines one by one.", "iss is a satellite from elements"),
    OperatorHelp("a place at latitude 51.48 and longitude 0", "A place on the Earth (degrees north and east; "
                 "'and height 46' in metres), with fields latitude, longitude and height.",
                 "here is a place at latitude 51.48 and longitude minus 0.12"),
    OperatorHelp("where iss is in the sky from here at \"2026-12-02 18:00\"", "Where a satellite (or 'the sun') is "
                 "in the sky from a place at a time (UTC): azimuth (degrees from north, through east), elevation "
                 "(degrees above the horizon), distance (km), sunlit (yes or no). 'where iss is at T' is the point "
                 "of the Earth it is over: latitude, longitude, height (km).",
                 'show where iss is in the sky from here at "now"'),
    OperatorHelp("the passes of iss over here from T1 to T2", "Every time a satellite rises over a place between "
                 "two times (UTC), each a pass with rises, highest, sets (times as text, UTC), elevation and azimuth "
                 "(at its highest), rise azimuth, set azimuth, and visible (in sunlight while the sky there is dark). "
                 "'above 10 degrees' counts it as risen only from 10 degrees up.",
                 'for each pass in the passes of iss over here from "2026-12-02" to "2026-12-09":'),
    OperatorHelp("a box 10 by 20 by 5 millimetres", "A solid shape (the design and 3D pillar), standing on the ground "
                 "and centred: width (x), depth (y), height (z). Also 'a cylinder of radius 3 and height 10 "
                 "millimetres' (or 'of diameter 6'), 'a sphere of radius 5 millimetres', 'a cone of radius 5 and "
                 "height 10 millimetres' ('and top radius 2'), 'a cube of side 10 millimetres'. Lengths are "
                 "millimetres; a unit at the end covers them all ('a box 1 by 2 by 3 centimetres').",
                 "part is a box 10 by 20 by 5 millimetres"),
    OperatorHelp("2 centimetres", "A length, made millimetres as it is read: 2 centimetres is 20. Also millimetres "
                 "(mm), centimetres (cm), metres, inches (and the same with -meter).",
                 "show 2 centimetres plus 5 millimetres"),
    OperatorHelp("plate minus peg", "With shapes: 'minus' cuts the second away from the first, 'plus' joins them into "
                 "one solid, and 'the overlap of a and b' is only the part in both. As sentences: 'cut peg from "
                 "plate', 'join post to plate', 'cut a hole of radius 3 through the top of plate', 'round the edges "
                 "of plate by 1 millimetre'.", "part is plate minus a cylinder of radius 2 and height 10"),
    OperatorHelp("part moved up by 5", "A moved copy of a shape: 'moved up by 5' (down, left, right, forwards, "
                 "backwards), 'moved by 10, 0, 2' (x, y, z), 'rotated by 90 degrees around the z axis', 'scaled by 2', "
                 "'repeated 4 times 10 apart along x', 'repeated 6 times around the z axis'. As sentences: 'move part "
                 "up by 5', 'rotate part by 90 degrees around the z axis', 'scale part by 2'.",
                 "row is peg repeated 4 times 10 apart along x"),
    OperatorHelp("a NACA 2412 aerofoil with a chord of 150 millimetres", "A wing's cross-section: the flat outline "
                 "of a NACA four-digit aerofoil (NACA Report 460): the first digit is its camber (in % of the chord), "
                 "the second where the camber is highest (in tenths), the last two its thickness (in %). Its nose is "
                 "at 0, 0, 0, its chord along x, and it faces along y: 'root extruded by 300' is a straight wing "
                 "300 mm long, and 'a loft from root to tip' goes smoothly from one outline to another (moved out "
                 "along y).", "root is a NACA 2412 aerofoil with a chord of 200 millimetres"),
    OperatorHelp("the print check of part", "Checks a shape (or 'the file \"part.stl\"') is ready to 3D print: "
                 "a record with watertight and ready (yes or no), problems (text: 'none', or what is wrong: open "
                 "edges, faces the wrong way round, triangles that cross or have no area), triangles, volume, width, "
                 "depth and height.", "check is the print check of bracket"),
    OperatorHelp("a shape from \"part.step\"", "The exact shape saved in a STEP file (by Alankar or a CAD "
                 "program), in millimetres. Save one with 'save part as \"part.step\"' (or .stl and .3mf, for "
                 "printing).", "part is a shape from \"part.step\""),
    OperatorHelp("the computer's processor", "Readings of the computer the program runs on: 'the computer's "
                 "processor' (name, cores, threads, usage %, speed and base speed in GHz, core usage: a list of %), "
                 "'the computer's memory' (total, used, free in GB, usage %), 'the computer's drives' (a list: "
                 "name, label, type, model, total and free in GB, usage %, read speed and write speed in MB a "
                 "second), 'the computer's battery', 'the computer's network' and 'the running programs' (the "
                 "most memory first). No administrator rights needed.", "show the computer's memory's free"),
    OperatorHelp("the graphics card", "The first NVIDIA graphics card, read through NVIDIA's driver: name, "
                 "driver, usage %, memory activity %, temperature (degrees Celsius), memory total, used and free "
                 "(GB), power and power limit (watts), clock speed, memory clock and highest clock (MHz), "
                 "performance state (0 is the fastest) and limited by (what holds it back now). 'the graphics "
                 "cards' is a list of them all.", "show the graphics card's temperature"),
    OperatorHelp("the computer's temperatures", "Every temperature the computer has (the processor, graphics "
                 "cards, drives, the battery), each with name, degrees (Celsius), readable (yes or no) and why "
                 "(in words, when Windows doesn't give it). Also 'the computer's fans' (speed: % of its highest). "
                 "A reading the computer doesn't give (a cloud or virtual machine's drive has no sensor) is never a "
                 "made-up number: check 'readable' first, since reading its degrees or speed anyway stops the "
                 "program with why ('try to ... if that fails' carries on instead).",
                 "show the length of the computer's temperatures"),
    OperatorHelp("encrypt \"my message\" with the password p", "Encrypted text (\"alankar-encrypted:...\"), safe to "
                 "keep or send: Argon2id makes a key from the password, with a new random salt each time, and "
                 "XChaCha20-Poly1305 encrypts it (libsodium: 'alankar install security'). 'decrypt secret with the "
                 "password p' gives the text back; a wrong password, or a change to it, is a failure. 'encrypt "
                 "message for ravi's public key' encrypts it for a public key instead, so only that key's private "
                 "key decrypts it ('decrypt secret with keys's private key'). Ask for the password; don't write it "
                 "in the program.", "secret is encrypt \"my message\" with the password p"),
    OperatorHelp("a new key pair", "A public and a private key, made together: 'keys's public key' is text to share "
                 "(others encrypt for it, and check your signatures with it), 'keys's private key' is kept hidden "
                 "(it is never shown or written as it is; 'save keys's private key to \"me.key\" with the "
                 "password p' saves it encrypted, and 'the private key from \"me.key\" with the password p' loads "
                 "it again). Ed25519 signs and X25519 encrypts.", "keys is a new key pair"),
    OperatorHelp("sign message with keys's private key", "A signature (text, \"alankar-signature:...\"): Ed25519, "
                 "made with a private key. 'the signature s of message checks out with keys's public key' is yes "
                 "only if exactly that message was signed by that key; any change to either makes it no. 'sign "
                 "the file \"report.pdf\" with ...' and 'the signature s of the file ... checks out with ...' do "
                 "the same for a file.", "signature is sign \"I agree\" with keys's private key"),
    OperatorHelp("the SHA-256 of \"text\"", "A fingerprint, as 64 hexadecimal letters and digits: any change to "
                 "the text (or 'the SHA-256 of the file \"photo.jpg\"') changes it completely. Also SHA-512. MD5 and "
                 "SHA-1 are there only to check old files against old fingerprints: they are broken, so the "
                 "compiler warns, and strict mode refuses them.", "show the SHA-256 of the file \"setup.exe\""),
    OperatorHelp("protect p for storing", "A password made safe to keep in a file or a database "
                 "(\"$argon2id$...\"): Argon2id, slow on purpose and salted, so a stolen copy can't be turned "
                 "back into the password. Keep this, never the password; 'the password typed matches stored' says "
                 "whether a password typed later is the same one.", "stored is protect password for storing"),
    OperatorHelp("a random key of 32 bytes", "A random secret from the operating system's generator, made for "
                 "secrets (not 'a random number', which is for games): 32 bytes as 64 hexadecimal letters and "
                 "digits. 'a random password of 20 letters' gives capital and small letters and digits.",
                 "token is a random key of 32 bytes"),
    OperatorHelp("a recording of 3 seconds from the microphone", "A sound: the next 3 seconds the microphone hears, "
                 "32,000 samples a second (the signals pillar). The microphone stays on until 'stop listening' or the "
                 "end of the program, so each recording carries on where the last stopped. A sound has length "
                 "(seconds), rate (samples a second) and loudness (decibels below full scale: 0 is the loudest, "
                 "silence is -120). Windows cleans the sound up for a voice; for music, 'a raw recording of 3 "
                 "seconds from the microphone' asks for the microphone's own sound, so a long, steady note isn't "
                 "taken for noise and faded out (a microphone that can't give it says so in a note). A missing or "
                 "blocked microphone is a failure; the message says which Windows setting to turn on.",
                 "clip is a recording of 3 seconds from the microphone"),
    OperatorHelp("a sound from \"call.wav\"", "The sound in a WAV file (any number of channels, averaged into one; "
                 "8 to 32 bits, or decimals). 'save clip to \"clip.wav\"' writes one. For other formats, the media "
                 "pillar's 'save the sound of ... to' makes a WAV file.", "clip is a sound from \"call.wav\""),
    OperatorHelp("a tone of 440 hertz for 2 seconds", "A sound made for testing, at 32,000 samples a second: a tone "
                 "(one frequency), 'a sweep from 500 to 4000 hertz for 2 seconds' (rising evenly), 'a noise for 1 "
                 "second' (white noise, the same every run) or 'a silence for 1 second'. 'at minus 20 decibels' "
                 "says how loud (the usual is minus 12). Sounds are put together with 'joined with' (one after "
                 "the other), 'plus' (heard together) and 'times' (2 is twice as loud), and cut with 'the part of "
                 "clip from 1 to 2.5 seconds'.", "beep is a tone of 440 hertz for 0.5 seconds"),
    OperatorHelp("the frequencies of clip", "A sound's frequencies (a Fourier transform, averaged over the whole "
                 "sound): its peaks, the strongest first (up to 10), each with hertz and strength (decibels, as "
                 "loudness is: a tone's strength is its loudness). 'the strongest frequency of clip' is the "
                 "strongest's hertz.", "show the strongest frequency of clip"),
    OperatorHelp("the birds in clip", "The birds heard in a sound, named by BirdNET+ V3.0 (a trained model by The "
                 "BirdNET Team, Apache-2.0; 'alankar install signals'). The sound is cut into 3-second pieces; "
                 "each name has name, scientific name, group, confidence (a percentage), start and end (seconds). "
                 "'the sounds in clip' names insects, frogs, mammals and other sounds (a siren, music) too. 'with "
                 "at least 80 percent confidence' leaves out the less likely (the usual is 50). Powered by BirdNET.",
                 "for each bird in the birds in clip:"),
    OperatorHelp("the events in clip", "The moments in a sound that stand out from its background (12 decibels "
                 "above its quietest tenth): a list, each with start, end and length (seconds), loudness "
                 "(decibels) and frequency (the strongest, in hertz). A sound that is the same all through has "
                 "none.", "for each call in the events in clip:"),
    OperatorHelp("the computer's power plan", "The power plan in use, as text (\"Balanced\"). Also 'the "
                 "computer's power plans' (a list), 'the computer's power mode' (Windows 11's: best power "
                 "efficiency, balanced or best performance) and 'the priority of this program' (or of a running "
                 "program). A program that starts with 'allow hardware changes' can set them, and each is put back "
                 "when it ends.", "show the computer's power plan"),
    OperatorHelp("the volume of part", "How much space a shape takes, in cubic millimetres. Also 'the surface area "
                 "of part' (square millimetres) and 'the width of part', 'the depth of part', 'the height of part' "
                 "(its size along x, y and z, in millimetres).", "show the volume of part"),
    OperatorHelp("x rounded", "The nearest whole number (halves go away from zero). Also 'rounded up', 'rounded "
                 "down', and 'rounded to 2 decimal places' (a number; 'with 2 decimal places' gives text).",
                 "show 2.5 rounded"),
    OperatorHelp("a new line", "Text that starts a new line. Also 'a tab', and 'a quote mark' (a \" inside text).",
                 'show "first line" joined with a new line joined with "second line"'),
    OperatorHelp("15 March 2024", "A date. Also 'today' and 'the time now' (text: 14:05). 'the day of the week "
                 "of d', 'the day of d', 'the month of d', 'the year of d'; 'd plus 3 days' (or weeks); 'the number of "
                 "days from a to b'; 'a is before b', 'a is after b'.", "show the day of the week of 15 March 2024"),
    OperatorHelp("x as JSON", "The value written as JSON, the text format programs use to share data: "
                 '{"name": "Asha", "age": 20}.', "write student as JSON to the file student.json"),
    OperatorHelp("the JSON in page", "Reads JSON text (a web API's answer, a .json file) into a JSON value. Inside "
                 "it: 'data's name' is a field of an object, 'item 2 of data' an item of a list, 'for each day in "
                 "data' goes through a list, 'the fields of data' are an object's field names, 'the length of data' "
                 "counts a list's items, and 'the kind of data' is \"text\", \"number\", \"true or false\", "
                 "\"null\", \"list\" or \"object\". 'show data' shows text as it is, anything else as JSON. If the "
                 "text isn't JSON, it fails, saying the line and the letter where the mistake is (see 'try to').",
                 "data is the JSON in page"),
    OperatorHelp("data as a list of numbers", "A JSON value as Alankar's own: 'as text', 'as a number', 'as a "
                 "whole number', 'as yes or no' (JSON's true and false), 'as a list of ...' and 'as a table of ...' "
                 "(an object: a table from each field's name to its value), with text, numbers, whole numbers, yes "
                 "or no values, JSON values, lists of ... or tables of ... after them. If it is another kind, it "
                 "fails, saying where in the JSON and what is there. Maths after it goes in brackets: '(data's age "
                 "as a whole number) plus 1'.", "temperatures is data's daily's highest as a list of numbers"),
    OperatorHelp("data is null", "Yes if a JSON value is JSON's null (nothing); 'is not null' is the opposite.",
                 "if data's phone is null, show \"No phone number\""),
    OperatorHelp("apply sentence to each x in items", "A new list: the taught sentence used on each item. "
                 "'apply double to 5' uses it once. A sentence named without a value is a value itself: "
                 "'action is double', then 'apply action to 5'; it can be given to another sentence too.",
                 "show apply double to each number in numbers"),
    OperatorHelp("hexadecimal ff", "A whole number written in base 16 (also 'binary 1010' and 'octal 17'). "
                 "'x in hexadecimal' (or binary, octal) writes a whole number that way, as text. Long numbers can "
                 "have underscores: 1_000_000.", "show hexadecimal ff"),
    OperatorHelp("12 bitwise and 10", "Works on the bits of two whole numbers: bitwise and, bitwise or, bitwise "
                 "xor; 'bitwise not x' turns every bit round; 'x shifted left by 4' and 'shifted right by' move the "
                 "bits (by 0 to 63 places).", "show 12 bitwise and 10"),
    OperatorHelp("the setting PATH from the environment", "A setting the computer gives every program (an "
                 "environment variable), as text; nothing if there is no such setting, so say what to use then: "
                 "'the setting HOME from the environment, or \"unknown\" if nothing'.",
                 'show the setting USERNAME from the environment, or "unknown" if nothing'),
    OperatorHelp("the words typed after the program's name", "A list of the words typed after the program's "
                 "name when it was started (its command-line arguments), for example 'greet.exe Asha Ravi'. "
                 "'alankar run greet.alk Asha Ravi' passes them on.",
                 "for each name in the words typed after the program's name:"),
    OperatorHelp("the bytes of \"hi\"", "The bytes a text is kept in (UTF-8), as a list of whole numbers from 0 "
                 "to 255: 104, 105. 'the text from the bytes data' turns such a list back into text.",
                 'data is the bytes of "hi"'),
    OperatorHelp("this folder", "A list of the names of the files in the folder the program runs in. "
                 "'the folder \"data\"' lists another folder (it fails if there is none). 'the file notes.txt exists' "
                 "and 'the folder \"data\" exists' are yes or no.",
                 'show every file in this folder that ends with ".txt"'),
    OperatorHelp("2 to the power of 100", "Whole numbers usually go up to 9223372036854775807. A bigger number "
                 "written out, or worked out from numbers written out, is a huge whole number, with as many digits "
                 "as it needs; 'x as a huge number' makes one from a whole number. Plus, minus, times, power, 'is', "
                 "'the whole part of a divided by b' and 'the remainder of' work on them (dividing by a whole "
                 "number).", "show 2 to the power of 100"),
    OperatorHelp("a matrix of (1, 2), (3, 4)", "A grid of numbers, written row by row. 'a times b' multiplies "
                 "two matrices (the rows of a by the columns of b); plus and minus add and take away; a matrix times "
                 "a number multiplies every number in it. 'multiply matrix a by matrix b' makes a the product. A "
                 "matrix shows one row per line.", "show a times b"),
    OperatorHelp("3 plus 4i", "A complex number: a number written straight before i (4i) is that many times i, "
                 "the square root of minus 1. 'the square root of minus 1' is i. Plus, minus, times, divided by and "
                 "'is' work on them; 'the real part of z', 'the imaginary part of z' and 'the absolute value of z' "
                 "are decimal numbers.", "show the square root of minus 4"),
    OperatorHelp("x matches the pattern \"*@*.*\"", "Yes if the whole text fits the pattern: * is any text, ? any "
                 "one letter, # any one digit. 'matches the regular expression \"[a-z]+[0-9]*\"' uses a regular "
                 "expression instead; 'does not match' is the opposite. 'the matches of the regular expression "
                 "\"[0-9]+\" in text' is a list of every part of the text that fits. The pattern is written out, and "
                 "checked when the program is built.", 'if email matches the pattern "*@*.*":'),
    OperatorHelp("x ends with \"y\"", "Yes if the text x ends with y. Also 'x starts with y'.",
                 'if name ends with ".txt":'),
    OperatorHelp("the kind of x", "What kind of value x is, as text: \"whole number\", \"text\", \"list of "
                 "decimal numbers\", \"person\". 'the fields of student' is a list of a record's field names.",
                 "show the kind of total"),
    OperatorHelp("x, or y if nothing", "x, unless it is nothing; then y. It reads through record fields that "
                 "can be nothing: 'student's home's city, or \"unknown\" if nothing' is \"unknown\" when the student "
                 "has no home.", 'show student\'s home\'s city, or "unknown" if nothing'),
    OperatorHelp("nothing", "No value at all. A name given nothing must be checked with 'is nothing' or "
                 "'is not nothing' before it is used for anything except show or joined with.",
                 'if middle_name is not nothing:'),
    OperatorHelp("the average of scores", "The average (mean) of a list of numbers: all of them added up, "
                 "divided by how many there are. 'the sum of scores' adds them up. An empty list has no average "
                 "(a failure, see 'try to').", "show the average of scores"),
    OperatorHelp("apply sentence to each x in items at the same time", "Like 'apply ... to each', but the "
                 "items are shared out among the computer's cores and worked out side by side; the new list is "
                 "still in order.", "show apply double to each number in numbers at the same time"),
    OperatorHelp("building for arduino", "Yes when the program is being built for that kind of computer: windows "
                 "(alankar build or run on Windows), linux (alankar build or run on Linux, or alankar build for "
                 "linux), web (alankar build for web), arduino (alankar build for arduino) or bare "
                 "metal (alankar build for bare metal: no operating system). 'if building for arduino:' is decided "
                 "while building, so the steps for other computers are left out of the program altogether.",
                 "if building for windows:"),
    OperatorHelp("pin 2 is on", "On a board: yes if pin 2 is getting a signal ('pin 2 is off' for the opposite). "
                 "On a computer it is always no.", "if pin 2 is on:"),
    OperatorHelp("a channel", "A new channel: a queue that steps running at the same time pass values through. "
                 "'send 5 to results' puts a value on it; 'the next message from results' takes the one sent first, "
                 "waiting while it is empty ('for each message in results:' takes each until nothing more can "
                 "arrive).", "results is a channel"),
    OperatorHelp("the handwritten digits for training", "A data set of handwritten digits (MNIST): 60,000 "
                 "pictures of 28 by 28 grey dots for training a network, each with the digit it shows, or 10,000 "
                 "more 'for testing' that a network never learns from. 'alankar install ai' gets them.",
                 "training is the handwritten digits for training"),
    OperatorHelp("a data set from rows and answers", "A data set made from lists: each row a list of numbers "
                 "(one example), and the answer for each, a whole number counted from 0.",
                 "tiny is a data set from rows and answers"),
    OperatorHelp("the accuracy of reader on testing", "How often a network gives the right answer for a data "
                 "set, as a decimal percentage.", "show the accuracy of reader on testing"),
    OperatorHelp("where networks run", "Text saying where networks run: on the graphics card (with its name), "
                 "or on the processor when the computer has no NVIDIA graphics card.",
                 "show where networks run"),
    OperatorHelp("the time since the last frame", "In a game, how long the frame before took, in seconds (a "
                 "decimal, about 0.017 at 60 frames a second). Moving something by its speed times this keeps it "
                 "the same speed however fast the computer is.",
                 "change x to x plus 200 times the time since the last frame"),
    OperatorHelp("the time since the game started", "In a game, how many seconds of frames there have been (a "
                 "decimal).", "show the time since the game started"),
    OperatorHelp("the frames per second", "In a game, how many frames were drawn in the last second (a whole "
                 "number, about 60).", "draw text the frames per second in white at 10, 10"),
    OperatorHelp("the screen width", "In a game, how wide the game window is inside, in pixels (and 'the screen "
                 "height', how tall).", "x is the screen width divided by 2"),
    OperatorHelp("the space key is down", "In a game, yes while that key is held down ('is up': while it isn't). "
                 "Keys: the letters, the numbers, space, enter, escape, tab, backspace, the arrow keys (up, down, "
                 "left, right), shift, control, alt, f1 to f12, ...", "if the right key is down:"),
    OperatorHelp("the mouse x", "In a game, where the mouse pointer is across the window, in pixels from its left "
                 "edge (a whole number; 'the mouse y': down from the top). 'the mouse is down' is yes while the "
                 "left button is held.", "change player's x to the mouse x"),
    OperatorHelp("the controller's", "In a game, the first controller: 'the controller's a button is down' (a, b, "
                 "x, y, start, back, up, down, left, right, left bumper, ...) is yes or no; 'the controller's left "
                 "stick x' (or y; or the right stick) is a decimal from -1 to 1.",
                 "change player's x speed to 300 times the controller's left stick x"),
    OperatorHelp("touches", "In a game, yes when two sprites overlap (only sharing an edge isn't touching; a hidden "
                 "sprite touches nothing). Either can be a list of sprites: then, when any of them does.",
                 "if player touches coin, hide coin"),
    OperatorHelp("the mouse is over", "In a game, yes when the mouse pointer is on the sprite (or on any of a list "
                 "of them) and it isn't hidden.", "if the mouse is over start button, show \"Start!\""),
    OperatorHelp("a sprite", "Something in a game: a picture (or a coloured box) with a place and a speed. 'a "
                 "sprite from \"hero.png\" at 100, 200' is as big as its picture; '... with 6 pictures at ...' "
                 "uses a file of 6 pictures side by side, for 'animate'; 'a sprite 40 by 40 in gold at 100, 200' is "
                 "a coloured box. Its fields: x, y (its top-left corner), width, height, x speed, y speed (pixels "
                 "a second), picture, colour, pictures, frame, clock, hidden, standing and flipped.",
                 "player is a sprite from \"hero.png\" at 100, 200"),
    OperatorHelp("the colour", "A colour for a game, as text: 'the colour 255, 136, 0' (how much red, green and "
                 "blue, each from 0 to 255) is \"#FF8800\"; 'the colour sky blue' is \"sky blue\".",
                 "shade is the colour 255, 136, 0"),
    OperatorHelp("a picture from", "A picture read from a PNG, JPEG, BMP or GIF file (a phone's photo is turned "
                 "upright). Its fields: width, height (pixels) and file. 'save photo to \"small.jpg\"' writes one "
                 "(.png, .jpg or .bmp).", "photo is a picture from \"holiday.jpg\""),
    OperatorHelp("resized to", "A copy of a picture made another size: 'photo resized to 640 by 480', 'photo scaled "
                 "to 50 percent', 'photo cropped from 10, 20 to 200, 150' (pixels from 1 at the top left), 'photo "
                 "rotated 90 degrees clockwise', 'photo flipped', 'photo flipped upside down'.",
                 "small is photo scaled to 50 percent"),
    OperatorHelp("in grey", "A copy of a picture with a filter: 'in grey', 'in sepia', 'blurred' (or 'blurred by "
                 "5'), 'sharpened', 'brightened by 20 percent', 'darkened by 20 percent'; and 'the edges in photo'.",
                 "save photo in sepia to \"old.jpg\""),
    OperatorHelp("the things in", "The things a trained model finds in a picture, surest first: each has a name (80 "
                 "everyday kinds: person, dog, car, cup, ...), x, y, width, height and confidence (0 to 1). Needs "
                 "'alankar install vision'.", "for each thing in the things in photo"),
    OperatorHelp("the faces in", "Where the faces in a picture are: each has x, y, width, height and confidence. "
                 "Faces are only found and counted: nothing in Alankar recognises who a person is. 'photo with the "
                 "faces blurred' hides them.", "show the length of the faces in photo"),
    OperatorHelp("the text in", "The writing a trained model reads in a picture (English letters, digits and "
                 "punctuation), a line for each piece. Needs 'alankar install vision'.",
                 "show the text in a picture from \"sign.png\""),
    OperatorHelp("the words in", "What was said in a sound (a recording from the microphone, or 'a sound from "
                 "\"note.wav\"'), as text, in English or Hindi, whichever it sounds more like (Hindi in Devanagari); "
                 "'clip turned into Hindi text' (or English) when the language is known. 'the language spoken in clip' says which. Needs 'alankar "
                 "install speech'.", "show the words in a recording of 5 seconds from the microphone"),
    OperatorHelp("translated into", "Text translated on this computer: 'note translated into Hindi' (or into "
                 "English). 'translated into French by the AI' asks the AI instead (any language; it needs "
                 "OPENROUTER_API_KEY). Needs 'alankar install speech'.", "show \"Good morning\" translated into Hindi"),
    OperatorHelp("the speech of", "Text read aloud by a Windows voice, as a sound to play or save: Hindi if it is "
                 "written in Devanagari, otherwise English; 'the speech of note in Hindi' says which. 'read note aloud' "
                 "reads it aloud straight away.", "save the speech of \"Hello\" to \"hello.wav\""),
    OperatorHelp("the command in", "Which of a list of commands someone said, allowing for small differences, or "
                 "\"\" if none was: 'the command in the words in clip out of commands'.",
                 "show the command in \"please turn the lights on\" out of commands"),
    OperatorHelp("a new document", "A document to fill and save as a PDF: A4, upright. 'a new landscape "
                 "document', 'a new document on letter paper' (A4, A5, A3, letter, legal), 'a new document of 100 by "
                 "150 millimetres'. 'add' puts things in it: text, a list, a list of records (a table), 'the heading "
                 "...', 'the table of ...', 'the bar chart of ...', 'the picture \"logo.png\"', 'the footer ...'; "
                 "'save report to \"report.pdf\"' saves it.", "report is a new document"),
    OperatorHelp("a new sheet of", "A sheet of labels, 'a new sheet of 3 by 7 labels' (A4, or 'on letter paper'): "
                 "each 'add' fills the next label, and a list of text fills one, a line for each item.",
                 "labels is a new sheet of 3 by 7 labels"),
    OperatorHelp("the heading", "A part of a document, written only in 'add ... to': 'the heading X', 'the "
                 "subheading X', 'the text X', 'the bold text X' (each may end 'on the right' or 'in the middle'), "
                 "'the table of rows, with the headings \"Item\", \"Price\"', 'the bar chart of sales, titled "
                 "\"Sales\"' (line, pie), 'the picture \"logo.png\" 40 millimetres wide', 'the footer X', 'a new "
                 "page', 'a line across'.", "add the heading \"Invoice\" to report"),
    OperatorHelp("the text of the PDF", "The text in a PDF, a blank line between its pages; 'the pages of the PDF "
                 "...' gives a list, a page's text each. Needs 'alankar install documents'.",
                 "show the text of the PDF \"report.pdf\""),
    OperatorHelp("the printers on this computer", "A list of the printers' names; 'the default printer' is the one "
                 "'print the PDF ...' uses unless another is named.", "show the printers on this computer"),
    OperatorHelp("the third Monday of the month of d", "A date: the first to fifth (or last) weekday of the month "
                 "d is in. A month without a fifth one is a failure.", "show the last Friday of the month of today"),
    OperatorHelp("the appointments in the calendar", "A list of the appointments in an .ics calendar, each once, as "
                 "written; add 'from d1 to d2' for every one on those days, repeats worked out, in this computer's "
                 "time zone.", "show the appointments in the calendar \"work.ics\" from today to today plus 7 days"),
    OperatorHelp("an appointment", "An appointment (name, day, starts, ends, last day, place, notes, repeats): "
                 "'on' a date, 'at' a time ('for 1 hour'; no time: all day, 'for 3 days'), then ', at the place ...', "
                 "', with the notes ...', ', every week' (and other repeats). 'save diary to \"diary.ics\"' saves a "
                 "list of them.", "a is an appointment \"Dentist\" on 15 March 2027 at 9:30am for 1 hour"),
    OperatorHelp("a note \"A4\" for 1 beat", "A sound (the sound and music pillar): a note (a letter, # or b, an "
                 "octave: \"C4\" is middle C) for some beats or seconds. Also 'a chord \"C major\" for 2 beats' "
                 "(\"Am\", \"G7\", \"Fmaj7\", \"Dm7\", ...), 'a tune \"C4 D4 E4:2 - [C major]:4\"' (':' beats, - a "
                 "rest, [ ] together) and 'a rhythm \"k.h.s.h.\"' (half a beat each: k kick, s snare, h hi-hat, c "
                 "clap, . rest). Each may end 'on the piano' (organ, flute, guitar, bell, plain) and 'at 100 beats "
                 "a minute' (the usual is 120).", 'tune is a tune "E4 G4 C5:2" on the flute'),
    OperatorHelp("clip faded out over 2 seconds", "The sound with its end (or, 'faded in over', its start) "
                 "faded smoothly to silence.", "song is song faded out over 2 seconds"),
    OperatorHelp("the pitch of clip", "The note heard in a sound most of the time: hertz, note (\"A4\"; \"\" "
                 "if there is none) and cents (how far off, a hundredth of a step: minus is flat). 'the notes in "
                 "clip' lists a melody's notes (note, hertz, start, length); 'the tempo of clip' is its beats a "
                 "minute (0 for no steady beat). 'the note of 440 hertz' is \"A4\"; 'the frequency of the note "
                 "\"A4\"' is 440.", "p is the pitch of clip"),
    OperatorHelp("the window titled", "A program window already open whose title has these words in it (for "
                 "'type', 'click' and the others). Never a web browser's.", 'form is the window titled "Order form"'),
    OperatorHelp("a place \"Home\" at latitude 51.5 and longitude -0.12", "A place (the maps pillar): its "
                 "latitude, longitude, height and name. 'the place \"Paris\"' finds a town or city in the map data "
                 "('alankar install maps'; \"Paris, France\" to choose).", 'home is a place "Home" at latitude 51.5 '
                 'and longitude minus 0.12'),
    OperatorHelp("the distance from a to b", "How far apart two places are over the Earth, in kilometres ('... in "
                 "miles' for miles).", "far is the distance from home to the place \"Paris\""),
    OperatorHelp("the route from a to b", "The way by road from one place to another (the map data's major "
                 "roads): start, end, kilometres, description (\"about 420 km by major roads\": approximate) and "
                 "points. 'the route in \"walk.gpx\"' and 'the places in \"walk.gpx\"' read GPX and GeoJSON files; "
                 "'save trip to \"trip.gpx\"' (.geojson, .png) and 'show trip in a window' save and show them.",
                 "trip is the route from the place \"Delhi\" to the place \"Mumbai\""),
    OperatorHelp("a cloud copy of \"notes.txt\"", "The file put in Alankar's cloud storage (the cloud pillar: Amazon "
                 "S3), after asking: a cloud file, with its name, size and address. 'the cloud files' lists them; "
                 "'save notes to \"copy.txt\"' fetches one again.", 'notes is a cloud copy of "notes.txt"'),
    OperatorHelp("a cloud function from \"word_count.alk\"", "An Alankar program made a cloud function (AWS Lambda), "
                 "after asking. It is given text as the first of the words typed after its name, and what it shows "
                 "is the result: 'the result of counter on notes' (a cloud file) or 'on \"some text\"'.",
                 'counter is a cloud function from "word_count.alk"'),
    OperatorHelp("everything Alankar made in the cloud", "A list of text, a line for each thing Alankar made in the "
                 "cloud. 'clean up the cloud' deletes it all, after asking.",
                 "for each thing in everything Alankar made in the cloud:"),
    OperatorHelp("the text in the box", "What a box in a program window holds, found by its name (its label): "
                 "'the text in the box \"Total\" of form'. 'the text showing in w' is its main text. A password "
                 "box is never read.", 'show the text in the box "Total" of form'),
    OperatorHelp("the controls in", "A list of what a program window has to click and type into, each like "
                 "'button \"Save\"' or 'box \"Name\"', to find the names to use.", "show the controls in form"),
    OperatorHelp("the next key pressed", "Waits for a key to be pressed, and gives it as text: the letter typed "
                 "(\"a\", \"A\", \"7\", \"?\", \"é\"), or the key's name: \"enter\", \"backspace\", \"tab\", "
                 "\"escape\", \"space\" is \" \", \"up\", \"down\", \"left\", \"right\", \"home\", \"end\", "
                 "\"page up\", \"page down\", \"insert\", \"delete\", \"f1\" to \"f12\". Nothing is shown: "
                 "'show key without a new line' shows it. When what is typed comes from a file instead of the "
                 "keyboard, it is the next letter of the file, and the end of a line is \"enter\".",
                 "key is the next key pressed"),
    OperatorHelp("the free memory", "How many bytes of memory are free: on a board, its own count; on bare metal "
                 "(Alankar OS), its memory manager's. 'the used memory' is how many bytes Alankar OS has handed out "
                 "(bare metal only). On Windows, memory is Windows' to share among every program, so neither is "
                 "there.", "show the free memory"),
    OperatorHelp("( ... )", "Round brackets group maths, so it is worked out first.", "show (2 plus 3) times 4"),
)
OPERATOR_WORDS = {"plus", "minus", "times", "divided", "joined", "sum", "remainder", "than", "least", "most",
                  "power", "squared", "cubed", "list", "length", "cloud", "item", "empty", "capitals", "replaced",
                  "decimal", "places", "split", "spaces", "without", "random", "part", "table", "keys", "values", "items", "every",
                  "whose", "sorted", "smallest", "largest", "position",
                  "square", "root", "sine", "cosine", "tangent", "logarithm", "natural", "absolute", "rounded",
                  "degrees", "radians", "json", "kind", "fields", "take", "first", "last", "apply", "each", "hexadecimal", "binary", "octal", "bitwise", "xor", "shifted", "left", "right", "setting",
                  "environment", "typed", "bytes", "folder", "exists", "ends", "starts", "matches",
                  "match", "pattern", "regular", "expression", "real", "imaginary", "matrix", "huge",
                  "channel", "next", "average", "same", "building", "windows", "linux", "arduino", "web", "bare", "metal", "pressed",
                  "handwritten", "accuracy", "networks", "frame", "frames", "since", "started", "screen", "mouse", "controller", "key", "stick", "touches", "over",
                  "box", "cube", "cylinder", "sphere", "cone", "radius", "diameter", "volume", "surface", "area",
                  "overlap", "print", "check", "naca", "aerofoil", "airfoil", "chord", "extruded", "loft", "moved", "rotated", "scaled", "repeated", "apart", "along", "axis", "millimetre", "millimetres", "millimeter", "millimeters", "mm", "centimetre", "centimetres",
                  "centimeter", "centimeters", "cm", "metre", "metres", "meter", "meters", "inch", "inches",
                  "computer", "processor", "drives", "battery", "running", "programs", "graphics", "card",
                  "cards", "temperatures", "fans", "plan", "plans", "mode", "priority",
                  "encrypt", "decrypt", "signature", "protect", "storing", "sha-256", "sha-512", "sha-1", "md5",
                  "public", "private", "pair",
                  "recording", "raw", "microphone", "tone", "hertz", "sweep", "noise", "silence", "decibels",
                  "strongest", "frequency", "frequencies", "events", "birds", "sounds", "confidence",
                  "heart", "signal", "beats", "irregular", "marked", "made", "scan", "slice", "slices", "contrast",
                  "sample", "marks", "lung", "bone", "tissue", "brain",
                  "latitude", "longitude", "distance", "route", "miles", "kilometres", "kilometers",
                  "picture", "resized", "cropped", "flipped", "upside", "grey", "gray", "sepia", "blurred",
                  "sharpened", "brightened", "darkened", "edges", "faces", "things", "boxes", "percent",
                  "clockwise", "anticlockwise", "translated", "speech", "spoken", "voices", "hindi", "english",
                  "landscape", "subheading", "chart", "titled", "footer", "pdf", "printers"}
YES_NO_WORDS = {"yes": True, "true": True, "no": False, "false": False}
_COMPARISONS = [  # longest first
    (("before",), "less", "is before"), (("after",), "more", "is after"),
    (("more", "than"), "more", "is more than"), (("less", "than"), "less", "is less than"),
    (("at", "least"), "at least", "is at least"), (("at", "most"), "at most", "is at most"),
]
# Words that join an operator, for colouring.
OPERATOR_JOINING_WORDS = OPERATOR_WORDS | {"with", "by", "of", "is", "not", "and", "or", "more", "less", "at"}


def operator_help(word: str) -> OperatorHelp | None:
    """The help for an operator word, e.g. 'divided' -> 'a divided by b'."""
    word = {"with": "joined", "by": "divided"}.get(word, word)
    return next((o for o in OPERATORS if word in o.written.split()), None)


# The sentences this program teaches, while it is being read: their words -> (name, takes an input, the names
# of its named inputs).
TAUGHT: contextvars.ContextVar[dict[tuple[str, ...], tuple[str, bool, tuple[str, ...]]]] = contextvars.ContextVar(
    "taught", default={})


# The C functions this program uses ('use the C function abs'), while it is being read: name -> CFunction.
CFUNCTIONS: contextvars.ContextVar[dict] = contextvars.ContextVar("c_functions", default={})


# The kinds of each variant this program declares, while it is being read: 'circle' -> 'shape'.
VARIANTS: contextvars.ContextVar[dict[str, str]] = contextvars.ContextVar("variants", default={})


# The choices this program declares, while it is being read: option -> the choice it belongs to.
CHOICES: contextvars.ContextVar[dict[str, str]] = contextvars.ContextVar("choices", default={})


_BASES = {"hexadecimal": 16, "binary": 2, "octal": 8}

_DATE_PARTS = [  # 'the <words> of a date', longest first
    (("day", "of", "the", "week"), "weekday"), (("day",), "day"), (("month",), "month"), (("year",), "year"),
]

# 'the <words> of x': the maths functions, longest first.
_FUNCTIONS = [
    (("natural", "logarithm"), "ln"), (("square", "root"), "sqrt"), (("absolute", "value"), "abs"),
    (("sine",), "sin"), (("cosine",), "cos"), (("tangent",), "tan"), (("logarithm",), "log10"),
]


MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]


def _json_target(parser) -> tuple[str, int] | None:
    """At 'as': what a JSON value becomes ('as a list of numbers'), as the bridge's letters and how many words
    follow 'as'; None if the words aren't one of those kinds."""
    from ..bridges.json_reading.pillar import read_target
    words = []
    for token in parser.tokens[parser.i + 1:parser.i + 14]:
        if token.kind is not TokenKind.WORD:
            break
        words.append(token.value)
    return read_target(words)


class _Stuck(Exception):
    def __init__(self, at: int, missing: str = ""):
        self.at = at            # index of the token that could not be read (len(tokens) = ran out)
        self.missing = missing  # what was expected there, if known


class _Parser:
    def __init__(self, tokens: list[Token], line: SourceLine):
        self.tokens, self.line, self.i = tokens, line, 0
        self.named_inputs: set[str] = set()  # 'with greeting' after a taught sentence's value starts a named value

    def named_next(self) -> bool:
        """At 'with greeting ...' or 'and greeting ...', where greeting is a named input of the sentence being used?"""
        return (self.at("with") or self.at("and")) and self.word(1) in self.named_inputs

    def call(self, start: int, name: str, takes_input: bool, options: tuple[str, ...], whole: bool = False) -> Expr:
        """A taught sentence used: 'double 21', 'greet "Asha" with greeting "Hi"'. One that takes a value but is
        given none is the sentence itself, as a value: 'apply double to ...', 'action is double'.
        whole: the value runs to the end ('greet "Ravi" joined with "!"' as a sentence of its own)."""
        if takes_input and (self.i >= len(self.tokens) or self.tokens[self.i].kind in (
                TokenKind.COMMA, TokenKind.RIGHT_BRACKET) or self.word() in ("to", "and", "or", "is", "if", "otherwise")):
            return SentenceRef(self.line, name, span=self.span(start))
        argument = None
        if takes_input:
            outer, self.named_inputs = self.named_inputs, self.named_inputs | set(options)
            try:
                argument = self.choose() if whole else self.unary()
            finally:
                self.named_inputs = outer
        named = []
        while (self.at("with") or (named and self.at("and"))) and self.word(1) in options:
            option = self.tokens[self.i + 1]
            self.i += 2
            outer, self.named_inputs = self.named_inputs, self.named_inputs | set(options)
            try:
                named.append((option.value, self.join(), option.span))
            finally:
                self.named_inputs = outer
        return Call(self.line, name, argument, named=named, span=self.span(start))

    def word(self, ahead: int = 0) -> str | None:
        j = self.i + ahead
        if j < len(self.tokens) and self.tokens[j].kind is TokenKind.WORD:
            return self.tokens[j].value
        return None

    def at(self, *words: str) -> bool:
        return all(self.word(k) == w for k, w in enumerate(words))

    def expect(self, *words: str) -> None:
        if not self.at(*words):
            raise _Stuck(self.i, " ".join(words))
        self.i += len(words)

    def span(self, start: int) -> tuple[int, int]:
        return self.tokens[start].span[0], self.tokens[self.i - 1].span[1]

    def date(self, start: int, day: Token) -> Expr:
        import datetime
        month = MONTHS.index(self.word()) + 1
        year = self.tokens[self.i + 1]
        self.i += 2
        try:
            when = datetime.date(int(year.value), month, int(day.value))
        except (ValueError, TypeError):
            raise AlankarError(f"There is no such date as {self.line.span(self.tokens[start:self.i])}.", at=self.line,
                               why="That month doesn't have that many days (or the numbers aren't whole).",
                               fix="Check the day and the month.", span=self.span(start)) from None
        return DateLiteral(self.line, when.toordinal() - datetime.date(1970, 1, 1).toordinal(), span=self.span(start))

    def binary(self, start: int, op: str, left: Expr, right: Expr, word: str) -> BinaryOp:
        return BinaryOp(self.line, op, left, right, word, span=self.span(start))

    # Each level reads the levels that come before it in maths order.

    def whole(self) -> Expr:
        expr = self.choose()
        if self.i != len(self.tokens):
            raise _Stuck(self.i)
        return expr

    def choose(self) -> Expr:
        """'a if condition, otherwise b': the loosest of all, so either side can be any value.
        Also 'a, or b if nothing': a, or b when a is nothing."""
        start, when_yes = self.i, self.condition()
        if (self.i + 1 < len(self.tokens) and self.tokens[self.i].kind is TokenKind.COMMA
                and self.word(1) == "or"):
            back = self.i
            self.i += 2
            try:
                default = self.condition()
            except _Stuck:
                default = None
            if default is not None and self.at("if", "nothing"):
                self.i += 2
                return OrIfNothing(self.line, when_yes, default, span=self.span(start))
            self.i = back
        if not self.at("if"):
            return when_yes
        self.i += 1
        condition = self.condition()
        if self.i >= len(self.tokens) or self.tokens[self.i].kind is not TokenKind.COMMA:
            raise _Stuck(self.i, ", otherwise")
        self.i += 1
        self.expect("otherwise")
        return Choose(self.line, when_yes, condition, self.choose(), span=self.span(start))

    def condition(self) -> Expr:
        """or, then and, then not, then a comparison."""
        start, left = self.i, self.both()
        while self.at("or"):
            self.i += 1
            left = Logic(self.line, "or", left, self.both(), span=None)
            left.span = self.span(start)
        return left

    def both(self) -> Expr:
        start, left = self.i, self.negation()
        while self.at("and") and not self.named_next():
            self.i += 1
            left = Logic(self.line, "and", left, self.negation(), span=None)
            left.span = self.span(start)
        return left

    def negation(self) -> Expr:
        start = self.i
        if self.at("not"):
            self.i += 1
            operand = self.negation()
            return Not(self.line, operand, span=self.span(start))
        return self.comparison()

    def whose_part(self, name: str, every_start: int) -> Expr | None:
        """After 'whose ... and', a comparison whose subject is a field named on its own: 'paid is yes', 'not paid
        is yes', 'marks are at least 50' (the checker decides it is a field). None if the part doesn't start so."""
        start, negated = self.i, self.at("not")
        at = self.i + negated
        if not (at + 1 < len(self.tokens) and self.tokens[at].kind is TokenKind.WORD
                and self.tokens[at].value not in _NOT_A_FIELD):
            return None
        after = self.tokens[at + 1]
        if after.kind is not TokenKind.WORD or after.value not in ("is", "are", "ends", "starts", "matches", "does"):
            return None
        field = self.tokens[at]
        self.i = at + 1
        owner = NameRef(self.line, name, span=self.tokens[every_start + 1].span)
        left = FieldRef(self.line, owner, field.value, field.span, span=field.span, shorthand=True)
        found = self.comparison_rest(at, left)
        return Not(self.line, found, span=self.span(start)) if negated else found

    def comparison(self) -> Expr:
        start, left = self.i, self.join()
        if not (self.at("is") or self.at("ends", "with") or self.at("starts", "with") or self.at("matches")
                or self.at("does", "not", "match")):
            return left
        return self.comparison_rest(start, left)

    def comparison_rest(self, start: int, left: Expr) -> Expr:
        """'is more than 5' after a value (also 'are', as in 'whose marks are more than 80'), or 'ends with "x"',
        'starts with "x"'."""
        if self.at("matches") or self.at("does", "not", "match"):
            negated = self.at("does")  # email matches the pattern "*@*.*"
            self.i += 3 if negated else 1
            regular = self.pattern_kind()
            return Matches(self.line, left, self.join(), regular, negated, span=self.span(start))
        if self.at("ends", "with") or self.at("starts", "with"):
            word = f"{self.word()} with"
            self.i += 2
            return Compare(self.line, word, left, self.join(), word, span=self.span(start))
        if not (self.at("is") or self.at("are")):
            raise _Stuck(self.i, "is")
        self.i += 1
        op, word = "is", "is"
        if self.at("null") or self.at("not", "null"):  # data's temperature is null (JSON's null)
            negated = self.at("not")
            self.i += 2 if negated else 1
            from .tree import JsonValue
            return JsonValue(self.line, "is not null" if negated else "is null", [left], span=self.span(start))
        if self.at("not", "in"):
            self.i += 2
            op, word = "not in", "is not in"
        elif self.at("in"):
            self.i += 1
            op, word = "in", "is in"
        elif self.at("not"):
            self.i += 1
            op, word = "is not", "is not"
        else:
            for words, name, written in _COMPARISONS:
                if self.at(*words):
                    self.i += len(words)
                    op, word = name, written
                    break
        right = self.join()
        return Compare(self.line, op, left, right, word, span=self.span(start))

    def join(self) -> Expr:
        start = self.i
        left = self.text_tools(start, self.sum())
        while self.at("joined", "with"):
            self.i += 2
            right_start = self.i
            right = self.text_tools(right_start, self.sum())
            left = self.binary(start, "join", left, right, "joined with")
        return left

    in_every_condition = 0  # while reading the condition of 'every ...', 'sorted' belongs to the 'every'
    in_solutions = 0  # while reading 'the solutions of ...', 'for x' says which symbol (not a table's key)
    in_lengths = 0  # while reading a shape's lengths, a unit after one is for the shape to share out (design.py)

    def sorting(self, start: int, value: Expr) -> Expr:
        """'sorted', 'sorted by name', '... from smallest to largest' / 'from largest to smallest'."""
        self.expect("sorted")
        field = None
        if self.at("by"):
            self.i += 1
            if self.word() is None:
                raise _Stuck(self.i, "a field")
            field = self.word()
            self.i += 1
        largest_first = False
        if self.at("from", "smallest", "to", "largest"):
            self.i += 4
        elif self.at("from", "largest", "to", "smallest"):
            self.i += 4
            largest_first = True
        return Sort(self.line, value, field, largest_first, span=self.span(start))

    def text_tools(self, start: int, value: Expr) -> Expr:
        """Words after a value that change it: in capitals, with 2 decimal places, sorted by name, ..."""
        from .science import science_after
        while True:
            if self.at("sorted") and not self.in_every_condition:
                value = self.sorting(start, value)
            elif self.at("rounded"):
                self.i += 1
                if self.at("up") or self.at("down"):
                    how = self.word()
                    self.i += 1
                    value = Round(self.line, value, how, span=self.span(start))
                elif self.at("to"):
                    self.i += 1
                    places = self.sum()
                    if not (self.at("decimal", "places") or self.at("decimal", "place")):
                        raise _Stuck(self.i, "decimal places")
                    self.i += 2
                    value = Round(self.line, value, "places", places, span=self.span(start))
                else:
                    value = Round(self.line, value, "nearest", span=self.span(start))
            elif self.at("in") and self.word(1) in _BASES:
                base = _BASES[self.word(1)]  # 255 in hexadecimal
                self.i += 2
                value = InBase(self.line, value, base, span=self.span(start))
            elif self.at("as", "a", "huge", "number"):
                self.i += 4  # 1 as a huge number
                value = AsHuge(self.line, value, span=self.span(start))
            elif self.at("as", "json"):
                self.i += 2
                value = AsJson(self.line, value, span=self.span(start))
            elif self.at("as") and (target := _json_target(self)) is not None:
                how, taken = target  # data as a list of numbers
                self.i += 1 + taken
                from .tree import JsonValue
                value = JsonValue(self.line, "as", [value], how, span=self.span(start))
            elif self.at("in", "capitals"):
                self.i += 2
                value = TextChange(self.line, "upper", value, span=self.span(start))
            elif self.at("in", "small", "letters"):
                self.i += 3
                value = TextChange(self.line, "lower", value, span=self.span(start))
            elif (self.at("expanded") or self.at("factored") or self.at("where")) and (
                    changed := science_after(self, start, value)) is not None:
                value = changed  # f expanded, f where x is 2
            elif self.at("without", "the", "spaces", "around", "it"):
                self.i += 5
                value = TextChange(self.line, "trim", value, span=self.span(start))
            elif self.at("with") and not self.named_next():
                back = self.i
                self.i += 1
                if self.i >= len(self.tokens):
                    self.i = back
                    return value
                first = self.sum()
                if self.at("replaced", "by"):
                    self.i += 2
                    value = Replace(self.line, value, first, self.sum(), span=self.span(start))
                elif self.at("decimal", "places") or self.at("decimal", "place"):
                    self.i += 2
                    value = DecimalPlaces(self.line, value, first, span=self.span(start))
                else:
                    raise _Stuck(self.i, "replaced by")
            else:
                return value

    def sum(self) -> Expr:
        start, left = self.i, self.product()
        while (w := self.word()) in ("plus", "minus"):
            self.i += 1
            left = self.binary(start, w, left, self.product(), w)
        return left

    def product(self) -> Expr:
        start, left = self.i, self.unary()
        while True:
            if self.at("bitwise") and self.word(1) in ("and", "or", "xor"):
                op = self.word(1)  # 12 bitwise and 10
                self.i += 2
                left = self.binary(start, "bit_" + op, left, self.unary(), "bitwise " + op)
            elif self.at("shifted") and self.word(1) in ("left", "right") and self.word(2) == "by":
                way = self.word(1)  # 1 shifted left by 4
                self.i += 3
                left = self.binary(start, "shift_" + way, left, self.unary(), f"shifted {way} by")
            elif self.at("times"):
                self.i += 1
                left = self.binary(start, "times", left, self.unary(), "times")
            elif self.at("divided", "by"):
                self.i += 2
                left = self.binary(start, "divide", left, self.unary(), "divided by")
            else:
                return left

    def unary(self) -> Expr:
        start = self.i
        if self.at("bitwise", "not"):  # every bit turned round: bitwise not 0 is minus 1
            self.i += 2
            operand = self.unary()
            every_bit = NumberLiteral(self.line, -1, span=self.span(start))
            return self.binary(start, "bit_xor", operand, every_bit, "bitwise not")
        if self.at("minus"):
            self.i += 1
            operand = self.unary()
            return Negate(self.line, operand, span=self.span(start))
        return self.power()

    def dates_allowed(self, base: Expr) -> bool:
        """'3 days' only straight after 'plus' or 'minus' (so 'the number of days from' is unaffected)."""
        return isinstance(base, (NumberLiteral, NameRef, BinaryOp, Call)) and self.i >= 2 and \
            self.tokens[self.i - 2].kind is TokenKind.WORD and self.tokens[self.i - 2].value in ("plus", "minus")

    def power(self) -> Expr:
        """'a to the power of b', 'a squared', 'a cubed': before times, and before 'minus' in front."""
        start, base = self.i, self.primary()
        while True:
            if self.i < len(self.tokens) and self.tokens[self.i].kind is TokenKind.POSSESSIVE:
                self.i += 1  # student's name
                if self.word() is None:
                    raise _Stuck(self.i, "the name of a field")
                field = self.tokens[self.i]
                self.i += 1
                base = FieldRef(self.line, base, field.value, field.span, span=self.span(start))
            elif self.at("faded") and self.i + 3 < len(self.tokens):
                from .music import faded
                made = faded(self, base, start)  # clip faded out over 2 seconds
                if made is None:
                    break
                base = made
            elif self.at("touches") and self.i + 1 < len(self.tokens):
                self.i += 1  # player touches coin (a game's sprites)
                other = self.primary()
                base = GameValue(self.line, "touches", [base, other], span=self.span(start))
            elif (self.at("for") and not self.at("for", "each") and self.i + 1 < len(self.tokens)
                  and not self.in_solutions):
                self.i += 1  # prices for "pen"
                base = Lookup(self.line, base, self.unary(), span=None)
                base.span = self.span(start)
            elif (self.at("days") or self.at("day") or self.at("weeks") or self.at("week")) and self.dates_allowed(base):
                per = 7 if self.word().startswith("week") else 1  # 3 days, 2 weeks (after a date's plus/minus)
                self.i += 1
                base = Days(self.line, base, per, span=self.span(start))
            elif self.at("to", "the", "power", "of"):
                self.i += 4
                exponent = self.unary()  # 2 to the power of minus 1; 2 to the power of 3 to the power of 2
                base = self.binary(start, "power", base, exponent, "to the power of")
            elif self.at("squared") or self.at("cubed"):
                word = self.word()
                self.i += 1
                number = NumberLiteral(self.line, 2 if word == "squared" else 3, span=self.tokens[self.i - 1].span)
                base = self.binary(start, "power", base, number, word)
            elif self.word() in VISION_WORDS and (changed := vision_after(self, start, base)) is not None:
                base = changed  # photo resized to 640 by 480, photo in grey, photo with the faces blurred
            elif self.word() in SPEECH_WORDS and (changed := speech_after(self, start, base)) is not None:
                base = changed  # note translated into Hindi, note translated into French by the AI
            elif self.word() in DESIGN_WORDS and (changed := design_after(self, start, base)) is not None:
                base = changed  # 2 centimetres (a length, in millimetres)
            else:
                return base

    def based(self, start: int) -> Expr:
        """'hexadecimal ff', 'binary 1010', 'octal 17': a whole number written in another base. The digits are
        the tokens straight after, written with no spaces between them (1f is a number and a word)."""
        name, base = self.word(), _BASES[self.word()]
        self.i += 1
        first = self.i
        digits = self.tokens[self.i].text
        self.i += 1
        while (self.i < len(self.tokens) and self.tokens[self.i].kind in (TokenKind.WORD, TokenKind.NUMBER)
               and self.tokens[self.i].span[0] == self.tokens[self.i - 1].span[1]):
            digits += self.tokens[self.i].text
            self.i += 1
        try:
            value = int(digits.replace("_", ""), base)
        except ValueError:
            allowed = {16: "0 to 9 and a to f", 2: "0 and 1", 8: "0 to 7"}[base]
            raise AlankarError(f"'{digits}' isn't {'an' if name[0] in 'aeiou' else 'a'} {name} number.", at=self.line,
                               why=f"A {name} number uses only the digits {allowed}.",
                               fix="Check the digits.", span=(self.tokens[first].span[0], self.tokens[self.i - 1].span[1]))
        return NumberLiteral(self.line, value, span=self.span(start))

    def pattern_kind(self) -> bool:
        """'the pattern' (wildcards) or 'the regular expression': True for a regular expression."""
        if self.at("the", "pattern"):
            self.i += 2
            return False
        if self.at("the", "regular", "expression"):
            self.i += 3
            return True
        raise _Stuck(self.i, "the pattern")

    def file_name(self) -> Expr:
        """notes.txt or lib/data (one word with a dot or slash, kept exactly as written), or a value: "my notes.txt",
        a name holding one."""
        token = self.tokens[self.i]
        if token.kind is TokenKind.WORD and ("." in token.text or "/" in token.text or "\\" in token.text):
            self.i += 1
            return TextLiteral(self.line, token.text, span=token.span)
        return self.unary()

    def apply(self, start: int) -> Expr:
        """'apply double to 5', 'apply double to each number in numbers' (a new list), 'apply greet with greeting
        "Hi" to each name in names', 'apply action to 5' (a name holding a sentence)."""
        self.i += 1
        used = None
        for words, (name, takes_input, options) in sorted(TAUGHT.get().items(), key=lambda kv: -len(kv[0])):
            if self.at(*words):
                self.i += len(words)
                named = []
                while (self.at("with") or (named and self.at("and"))) and self.word(1) in options:
                    option = self.tokens[self.i + 1]
                    self.i += 2
                    named.append((option.value, self.sum(), option.span))
                used = (name, named, None)
                break
        if used is None:
            via = self.power()  # a name that holds a sentence
            used = ("", [], via)
        self.expect("to")
        name, named, via = used
        if self.at("each") and self.word(1) is not None and self.word(2) == "in":
            each = self.tokens[self.i + 1]
            self.i += 3
            source = self.unary()
            item = NameRef(self.line, each.value, span=each.span)
            call = Call(self.line, name, item, named=named, via=via, span=self.span(start))
            together = self.at("at", "the", "same", "time")
            if together:  # apply slow double to each number in numbers at the same time
                self.i += 4
            return BuildList(self.line, call, each.value, source, span=self.span(start), together=together)
        argument = self.unary()
        return Call(self.line, name, argument, named=named, via=via, span=self.span(start))

    def board_pin(self, start: int):
        """'the built-in light' or 'analogue input 1' (also 'analog'): a pin named the same on every board."""
        if self.at("the", "built-in", "light"):
            self.i += 3
            return BoardPin(self.line, "built-in light", span=self.span(start))
        if self.word() in ("analogue", "analog") and self.word(1) == "input" and self.i + 2 < len(self.tokens):
            self.i += 2
            number = self.unary()
            return BoardPin(self.line, "analogue input", number, span=self.span(start))
        return None

    def pin_reading(self, start: int):
        """'the voltage on pin 34', 'the reading on analogue input 1', 'the temperature from the sensor on ...';
        also 'the free memory'."""
        if self.at("the", "free", "memory") or self.at("the", "used", "memory"):
            used = self.word(1) == "used"
            self.i += 3
            return FreeMemory(self.line, used=used, span=self.span(start))
        for words, what in ((("the", "voltage", "on"), "voltage"), (("the", "reading", "on"), "reading"),
                            (("the", "temperature", "from", "the", "sensor", "on"), "temperature")):
            if self.at(*words) and self.i + len(words) < len(self.tokens):
                self.i += len(words)
                at = self.i
                pin = self.board_pin(at)
                if pin is None:
                    if not self.at("pin"):
                        raise AlankarError(f"'{' '.join(words)}' needs a pin after it.", at=self.line,
                                           why="A reading comes from one of the board's pins.",
                                           fix=f"For example '{' '.join(words)} pin 34' or "
                                               f"'{' '.join(words)} analogue input 1'.",
                                           span=self.tokens[at].span)
                    self.i += 1
                    pin = self.unary()
                return PinReading(self.line, what, pin, span=self.span(start))
        return None

    def ai_value(self, start: int):
        """The AI pillar's values (alankar/bridges/torch/pillar.py): 'the handwritten digits for training',
        'a data set from rows and answers', 'the accuracy of reader on testing', 'where networks run'."""
        if self.at("the", "handwritten", "digits", "for") and self.word(4) in ("training", "testing"):
            which = self.word(4)
            self.i += 5
            return AiValue(self.line, "digits", [], which=which, span=self.span(start))
        if self.at("where", "networks", "run"):
            self.i += 3
            return AiValue(self.line, "device", [], span=self.span(start))
        if self.at("the", "accuracy", "of") and self.i + 3 < len(self.tokens):
            self.i += 3
            network = self.power()
            self.expect("on")
            return AiValue(self.line, "accuracy", [network, self.power()], span=self.span(start))
        if self.at("a", "data", "set", "from") and self.i + 4 < len(self.tokens):
            self.i += 4
            rows = self.power()
            self.expect("and")
            return AiValue(self.line, "data", [rows, self.power()], span=self.span(start))
        return None

    def c_call(self, start: int) -> Expr:
        """'abs of minus 5', 'pow of 2 and 10', 'rand' (a C function that takes nothing)."""
        function = CFUNCTIONS.get()[self.word()]
        self.i += 1
        arguments = []
        if function.params:
            self.expect("of")
            arguments.append(self.sum())
            for _ in function.params[1:]:
                self.expect("and")
                arguments.append(self.sum())
        return CCall(self.line, function, arguments, span=self.span(start))

    def primary(self) -> Expr:
        start = self.i
        if self.i >= len(self.tokens):
            raise _Stuck(self.i, "a value")
        if self.at("apply") and self.i + 1 < len(self.tokens):
            return self.apply(start)
        taught = TAUGHT.get()
        for words in _taught_starting_with(taught, self.word()):
            if self.at(*words):  # a taught sentence, e.g. 'double 21' (the longest that fits)
                name, takes_input, options = taught[words]
                self.i += len(words)
                return self.call(start, name, takes_input, options)
        if self.word() in CFUNCTIONS.get():
            return self.c_call(start)
        if (ai := self.ai_value(start)) is not None:  # the accuracy of reader on testing
            return ai
        from .automation import automation_value
        if (automated := automation_value(self, start)) is not None:  # the window titled "Order form" (before vision's
            #                                                             'the text in photo')
            return automated
        from .music import music_value
        if (music := music_value(self, start)) is not None:  # a note "A4" for 2 beats, the pitch of clip
            return music
        from .cloud import cloud_value
        if (cloud := cloud_value(self, start)) is not None:  # a cloud copy of "notes.txt", the result of f on x
            return cloud
        from .maps import map_value
        if (mapped := map_value(self, start)) is not None:  # the place "Paris", the route from a to b (before
            #                                                 healthcare's 'the distance from X, Y to X, Y on scan')
            return mapped
        from .design import design_value
        if (shape := design_value(self, start)) is not None:  # a box 10 by 20 by 5 millimetres, the volume of part
            return shape
        from .system import system_value
        if (reading := system_value(self, start)) is not None:  # the computer's memory, the running programs
            return reading
        from .security import security_value
        if (secure := security_value(self, start)) is not None:  # encrypt "hi" with the password p, a new key pair
            return secure
        from .robotics import robot_value
        if (robot := robot_value(self, start)) is not None:  # the robot's heading, the red ball was found
            return robot
        from .healthcare import health_value
        if (health := health_value(self, start)) is not None:  # a heart signal from "100.hea", the beats in ecg
            return health
        from .vision import vision_value
        if (seen := vision_value(self, start)) is not None:  # a picture from "photo.jpg", the faces in photo
            return seen
        from .speech import speech_value
        if (said := speech_value(self, start)) is not None:  # the words in clip, the speech of note
            return said
        from .scheduling import scheduling_value
        if (timed := scheduling_value(self, start)) is not None:  # the appointments in the calendar "work.ics"
            return timed
        from .documents import documents_value
        if (made := documents_value(self, start)) is not None:  # a new document, the heading "Invoice"
            return made
        from .signals import signal_value
        if (heard := signal_value(self, start)) is not None:  # a tone of 440 hertz for 2 seconds, the events in clip
            return heard
        from .science import science_value
        if (science := science_value(self, start)) is not None:  # the derivative of f, a satellite from tle
            return science
        from .games import game_value
        if (game := game_value(self, start)) is not None:  # the time since the last frame
            return game
        if (reading := self.pin_reading(start)) is not None:  # the voltage on pin 34
            return reading
        if (named := self.board_pin(start)) is not None:  # the built-in light, analogue input 1
            return named
        if (self.at("pin") and self.i + 3 < len(self.tokens) and self.tokens[self.i + 1].kind is TokenKind.NUMBER
                and self.word(2) == "is" and self.word(3) in ("on", "off")):
            pin = NumberLiteral(self.line, self.tokens[self.i + 1].value, span=self.tokens[self.i + 1].span,
                                written=self.tokens[self.i + 1].text)
            on = self.word(3) == "on"
            self.i += 4
            return PinIsOn(self.line, pin, on, span=self.span(start))
        if self.at("building", "for") and self.word(2) is not None:
            target = self.word(2)
            words = 3
            if target == "bare" and self.word(3) == "metal":  # (a computer with no operating system)
                target, words = "bare metal", 4
            if target not in TARGETS:
                raise AlankarError(f"Alankar can't build for '{target}'.", at=self.line,
                                   why="It builds for windows, linux, web (a page in a browser), arduino (a board) and "
                                       "bare metal (a computer with no operating system).",
                                   fix="Use one of those: 'if building for arduino:'.",
                                   span=self.tokens[self.i + 2].span)
            self.i += words
            return BuildingFor(self.line, target, span=self.span(start))
        if self.word() in _BASES and self.i + 1 < len(self.tokens):
            return self.based(start)
        token = self.tokens[self.i]
        self.i += 1
        if (token.kind is TokenKind.NUMBER and self.word() in MONTHS and self.i + 1 < len(self.tokens)
                and self.tokens[self.i + 1].kind is TokenKind.NUMBER):
            return self.date(start, token)  # 15 March 2024
        match token.kind:
            case TokenKind.TEXT:
                return TextLiteral(self.line, token.value, span=token.span)
            case TokenKind.NUMBER if (self.word() == "i" and self.tokens[self.i].span[0] == token.span[1]):
                self.i += 1  # 4i, written with no space
                return Imaginary(self.line, token.value, span=self.span(start))
            case TokenKind.NUMBER:
                return NumberLiteral(self.line, token.value, span=token.span, written=token.text.replace("_", ""))
            case TokenKind.LEFT_BRACKET:
                inner = self.choose()
                if self.i >= len(self.tokens) or self.tokens[self.i].kind is not TokenKind.RIGHT_BRACKET:
                    raise _Stuck(self.i, ")")
                self.i += 1
                inner.span = self.span(start)
                return inner
            case TokenKind.WORD if token.value == "the" and self.at("average", "of"):
                self.i += 2
                return ListTotal(self.line, self.unary(), True, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("sum", "of"):
                self.i += 2
                left = self.sum()
                if not self.at("and"):  # the sum of scores: every item added up
                    return ListTotal(self.line, left, span=self.span(start))
                self.expect("and")
                return self.binary(start, "plus", left, self.sum(), "the sum of")
            case TokenKind.WORD if token.value == "split" and self.i < len(self.tokens):
                text = self.unary()
                self.expect("by")
                for word, separator, mode in (("commas", ",", "plain"), ("spaces", " ", "words"),
                                              ("lines", "\n", "lines")):
                    if self.at(word):
                        self.i += 1
                        given = TextLiteral(self.line, separator, span=self.tokens[self.i - 1].span)
                        return Split(self.line, text, given, mode, span=self.span(start))
                return Split(self.line, text, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("number", "in"):
                self.i += 2
                return NumberIn(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("json", "in"):
                self.i += 2  # the JSON in page
                from .tree import JsonValue
                return JsonValue(self.line, "read", [self.unary()], span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("whole", "part", "of"):
                self.i += 3
                return WholePart(self.line, self.product(), span=self.span(start))
            case TokenKind.WORD if token.value == "take" and self.at("the") and self.word(1) in (
                    "first", "last", "smallest", "largest") and self.at("the", self.word(1), "item", "from"):
                which = self.word(1)  # take the first item from queue
                self.i += 4
                items = self.power()
                field = None
                if which in ("smallest", "largest") and self.at("by") and self.word(1) is not None:
                    field = self.word(1)
                    self.i += 2
                return Take(self.line, which, items, field, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.word() in ("first", "last") and self.at(
                    self.word(), "item", "of"):
                which = self.word()  # the last item of stack
                self.i += 3
                items = self.unary()
                if which == "first":
                    return Item(self.line, NumberLiteral(self.line, 1, span=self.tokens[start + 1].span), items,
                                span=self.span(start))
                return Item(self.line, Length(self.line, items, span=items.span), items, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and (self.at("real", "part", "of")
                                                             or self.at("imaginary", "part", "of")):
                imaginary = self.word() == "imaginary"  # the real part of z
                self.i += 3
                return ComplexPart(self.line, self.unary(), imaginary, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("matches", "of"):
                self.i += 2  # the matches of the regular expression "[0-9]+" in text
                regular = self.pattern_kind()
                pattern = self.unary()
                self.expect("in")
                return Matches(self.line, self.unary(), pattern, regular, find_all=True, span=self.span(start))
            case TokenKind.WORD if token.value == "this" and self.at("folder"):
                self.i += 1  # this folder: the files where the program runs
                return FolderFiles(self.line, TextLiteral(self.line, ".", span=self.span(start)), span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.word() in ("file", "folder") and self.i + 1 < len(
                    self.tokens):
                folder = self.word() == "folder"  # the folder "data", the file notes.txt exists
                self.i += 1
                path = self.file_name()
                if self.at("exists"):
                    self.i += 1
                    return PathExists(self.line, path, folder, span=self.span(start))
                if not folder:
                    raise _Stuck(self.i, "exists")
                return FolderFiles(self.line, path, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("bytes", "of"):
                self.i += 2  # the bytes of "hi"
                return Bytes(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("text", "from", "the", "bytes"):
                self.i += 4  # the text from the bytes data
                return Bytes(self.line, self.unary(), to_text=True, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("words", "typed", "after", "the", "program") \
                    and self.i + 6 < len(self.tokens) and self.tokens[self.i + 5].kind is TokenKind.POSSESSIVE \
                    and self.word(6) == "name":
                self.i += 7  # the words typed after the program's name
                return TypedWords(self.line, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("setting") and self.i + 4 < len(self.tokens) \
                    and self.tokens[self.i + 1].kind in (TokenKind.WORD, TokenKind.TEXT) \
                    and self.word(2) == "from" and self.word(3) == "the" and self.word(4) == "environment":
                written = self.tokens[self.i + 1]  # the setting PATH from the environment (its name as written)
                self.i += 5
                name = written.value if written.kind is TokenKind.TEXT else written.text
                return Setting(self.line, name, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and (self.at("kind", "of") or self.at("fields", "of")):
                made = KindOf if self.word() == "kind" else FieldsOf
                self.i += 2
                return made(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("length", "of"):
                self.i += 2
                operand = self.unary()
                return Length(self.line, operand, span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("copy", "of"):
                self.i += 2  # a copy of player
                return CopyOf(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value in ("a", "an") and self.word() in VARIANTS.get() and self.word(1) != "with":
                option = self.tokens[self.i]  # 'a circle': which kind of shape (or one with no fields)
                self.i += 1
                return OptionLiteral(self.line, VARIANTS.get()[option.value], option.value, span=self.span(start))
            case TokenKind.WORD if token.value in ("a", "an") and self.word() and self.word(1) == "with" and (
                    self.word() not in _GOES_BETWEEN):  # ('a joined with b': a name called a, not a record)
                type_name = self.tokens[self.i].value  # a person with name "Asha" and age 20
                self.i += 2
                fields = []
                while True:
                    if self.word() is None:
                        raise _Stuck(self.i, "the name of a field")
                    name = self.tokens[self.i]
                    self.i += 1
                    fields.append((name.value, self.join(), name.span))
                    if self.named_next():
                        break
                    if (self.i + 1 < len(self.tokens) and self.tokens[self.i].kind is TokenKind.COMMA
                            and self.word(1) in ("a", "an")):
                        break  # 'a list of a task with ..., a task with ...': the comma starts the next item
                    if self.i < len(self.tokens) and (self.tokens[self.i].kind is TokenKind.COMMA or self.at("and")):
                        self.i += 1
                        continue
                    break
                return RecordLiteral(self.line, type_name, fields, span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("random", "whole", "number", "from"):
                self.i += 4
                low = self.sum()
                self.expect("to")
                return RandomWhole(self.line, low, self.sum(), span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("random", "item", "of"):
                self.i += 3
                return RandomItem(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("set", "of"):
                self.i += 2
                items = [self.join()]
                while self.i < len(self.tokens) and (self.tokens[self.i].kind is TokenKind.COMMA or self.at("and")):
                    self.i += 1
                    items.append(self.join())
                return SetLiteral(self.line, items, span=self.span(start))
            case TokenKind.WORD if token.value == "an" and self.at("empty", "set"):
                self.i += 2
                return SetLiteral(self.line, [], span=self.span(start))
            case TokenKind.WORD if token.value == "a" and (self.at("new", "line") or self.at("tab")
                                                          or self.at("quote", "mark")):
                special = {"new": "\n", "tab": "\t", "quote": '"'}[self.word()]
                self.i += 1 if self.at("tab") else 2
                return TextLiteral(self.line, special, span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("table", "of"):
                self.i += 2
                entries = []
                while True:
                    key = self.sum()
                    self.expect("to")
                    entries.append((key, self.join()))
                    if self.i < len(self.tokens) and (self.tokens[self.i].kind is TokenKind.COMMA or self.at("and")):
                        self.i += 1
                        continue
                    break
                return TableLiteral(self.line, entries, span=self.span(start))
            case TokenKind.WORD if token.value == "an" and self.at("empty", "table"):
                self.i += 2
                return TableLiteral(self.line, [], span=self.span(start))
            case TokenKind.WORD if token.value == "the" and (self.at("keys", "of") or self.at("values", "of")):
                values = self.word() == "values"
                self.i += 2
                return KeysOf(self.line, self.unary(), values, span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("matrix", "of"):
                self.i += 2  # a matrix of (1, 2), (3, 4)
                rows = []
                while True:
                    if self.i >= len(self.tokens) or self.tokens[self.i].kind is not TokenKind.LEFT_BRACKET:
                        raise _Stuck(self.i, "(")
                    self.i += 1
                    row = [self.join()]
                    while self.i < len(self.tokens) and self.tokens[self.i].kind is TokenKind.COMMA:
                        self.i += 1
                        row.append(self.join())
                    if self.i >= len(self.tokens) or self.tokens[self.i].kind is not TokenKind.RIGHT_BRACKET:
                        raise _Stuck(self.i, ")")
                    self.i += 1
                    rows.append(row)
                    if self.i + 1 < len(self.tokens) and (self.tokens[self.i].kind is TokenKind.COMMA or self.at("and")) \
                            and self.tokens[self.i + 1].kind is TokenKind.LEFT_BRACKET:
                        self.i += 1
                        continue
                    return MatrixLiteral(self.line, rows, span=self.span(start))
            case TokenKind.WORD if token.value == "matrix" and self.word() is not None and self.word() not in \
                    OPERATOR_JOINING_WORDS:
                return self.unary()  # 'matrix a': just a, said to be a matrix
            case TokenKind.WORD if token.value == "a" and self.at("list", "of"):
                self.i += 2
                items = [self.join()]
                if self.at("for", "each") and self.word(2) is not None:
                    self.i += 2  # a list of number times number for each number in numbers
                    name = self.word()
                    self.i += 1
                    self.expect("in")
                    return BuildList(self.line, items[0], name, self.unary(), span=self.span(start))
                while self.i < len(self.tokens) and (self.tokens[self.i].kind is TokenKind.COMMA or self.at("and")) \
                        and not self.named_next():
                    self.i += 1
                    items.append(self.join())
                return ListLiteral(self.line, items, span=self.span(start))
            case TokenKind.WORD if token.value == "a" and self.at("channel") and (
                    self.i + 1 == len(self.tokens) or self.word(1) not in ("of",)):
                self.i += 1
                return ChannelLiteral(self.line, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("next", "key", "pressed"):
                self.i += 3  # the next key pressed
                return NextKey(self.line, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("next", "message", "from"):
                self.i += 3
                return NextMessage(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "an" and self.at("empty", "list"):
                self.i += 2
                return ListLiteral(self.line, [], span=self.span(start))
            case TokenKind.WORD if token.value == "the" and any(self.at(*w, "of") for w, _ in _FUNCTIONS):
                words, name = next((w, n) for w, n in _FUNCTIONS if self.at(*w, "of"))
                self.i += len(words) + 1  # the square root of 16
                operand = self.unary()
                radians = False
                if name in ("sin", "cos", "tan"):
                    if self.at("radians"):
                        self.i += 1
                        radians = True
                    elif self.at("degrees") or self.at("degree"):
                        self.i += 1
                return MathsFunction(self.line, name, operand, radians, span=self.span(start))
            case TokenKind.WORD if token.value == "today":
                return DateNow(self.line, "today", span=token.span)
            case TokenKind.WORD if token.value == "the" and self.at("time", "now"):
                self.i += 2
                return DateNow(self.line, "time", span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("number", "of", "days", "from"):
                self.i += 4
                first = self.sum()
                self.expect("to")
                return DaysBetween(self.line, first, self.sum(), span=self.span(start))
            case TokenKind.WORD if token.value == "the" and any(self.at(*w, "of") for w, _ in _DATE_PARTS):
                words, part = next((w, p) for w, p in _DATE_PARTS if self.at(*w, "of"))
                self.i += len(words) + 1
                return DatePart(self.line, part, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "count" and self.at("each") and self.word(1) is not None:
                self.i += 2  # count each word in words
                self.expect("in")
                return CountEach(self.line, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "every" and self.word() is not None:
                name = self.word()  # every score in scores that is more than 50
                self.i += 1
                source = None
                if self.at("in"):
                    self.i += 1
                    source = self.unary()
                condition = None
                self.in_every_condition += 1
                if self.at("that"):
                    self.i += 1
                    left = NameRef(self.line, name, span=self.tokens[start + 1].span)
                    condition = self.comparison_rest(self.i, left)
                elif self.at("whose"):
                    self.i += 1
                    if self.word() is None:
                        raise _Stuck(self.i, "a field")
                    field = self.tokens[self.i]
                    self.i += 1
                    owner = NameRef(self.line, name, span=self.tokens[start + 1].span)
                    left = FieldRef(self.line, owner, field.value, field.span, span=field.span)
                    condition = self.comparison_rest(self.i, left)
                while condition is not None and (self.at("and") or self.at("or")):
                    op = self.word()
                    self.i += 1
                    part = self.whose_part(name, start) if isinstance(left, FieldRef) else None
                    condition = Logic(self.line, op, condition, part or self.negation(), span=self.span(start))
                self.in_every_condition -= 1
                found = Every(self.line, name, source, condition, span=self.span(start))
                if (self.i + 1 < len(self.tokens) and self.tokens[self.i].kind is TokenKind.COMMA
                        and self.tokens[self.i + 1].kind is TokenKind.WORD and self.tokens[self.i + 1].value == "sorted"):
                    self.i += 1  # 'every student whose ..., sorted by name'
                if self.at("sorted"):
                    found = self.sorting(start, found)
                return found
            case TokenKind.WORD if token.value == "the" and self.at("position", "of"):
                self.i += 2
                item = self.unary()
                self.expect("in")
                return Position(self.line, item, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "items" and self.i < len(self.tokens) and self.word() != "of" and (
                    self.word() not in _GOES_BETWEEN):  # ('items sorted': a name called items)
                first = self.power()
                self.expect("to")
                last = self.power()
                self.expect("of")
                return Slice(self.line, first, last, self.unary(), span=self.span(start))
            case TokenKind.WORD if token.value == "item" and self.i < len(self.tokens) and (
                    self.word() not in _GOES_BETWEEN) and self.tokens[self.i].kind is not TokenKind.POSSESSIVE:
                #  ('item plus 1', 'if item is 2', "item's text": a name called item)
                position = self.power()
                self.expect("of")
                items = self.unary()
                return Item(self.line, position, items, span=self.span(start))
            case TokenKind.WORD if token.value == "the" and self.at("remainder", "of"):
                self.i += 2
                left = self.unary()
                self.expect("divided", "by")
                return self.binary(start, "remainder", left, self.unary(), "the remainder of")
            case TokenKind.WORD if token.value == "the" and self.word() is not None:
                name = self.tokens[self.i]  # 'the result' means the name 'result'
                self.i += 1
                return NameRef(self.line, name.value, span=self.span(start))
            case TokenKind.WORD if token.value == "nothing":
                return NothingLiteral(self.line, span=token.span)
            case TokenKind.WORD if token.value in CHOICES.get():
                return ChoiceLiteral(self.line, CHOICES.get()[token.value], token.value, span=token.span)
            case TokenKind.WORD if token.value in YES_NO_WORDS:
                return YesNoLiteral(self.line, YES_NO_WORDS[token.value], span=token.span)
            case TokenKind.WORD:
                return NameRef(self.line, token.value, span=token.span)
        raise _Stuck(start)


def read_call(tokens: list[Token], line: SourceLine, words: tuple[str, ...]) -> Expr:
    """A taught sentence used on a line of its own: its words, its value (to the end of the line, or up to a
    named value), and any named values."""
    parser = _Parser(tokens, line)
    name, takes_input, options = TAUGHT.get()[words]
    parser.i = len(words)
    try:
        call = parser.call(0, name, takes_input, options, whole=True)
        if parser.i != len(tokens) and (parser.at("with") or parser.at("and")) and parser.word(1) is not None:
            unknown = tokens[parser.i + 1]
            raise AlankarError(
                f"'{name}' has no named value '{unknown.value}'.", at=line,
                why=f"Its named values are: {', '.join(options)}." if options else "It has no named values.",
                fix="Use one of its named values." if options else
                    f"Teach it one: 'to {name} ... with {unknown.value} ...:'.", span=unknown.span)
        if parser.i != len(tokens):
            raise _Stuck(parser.i)
        return call
    except _Stuck as stuck:
        raise _explain(tokens[len(words):] or tokens, line, stuck) from None


def read_value(tokens: list[Token], line: SourceLine) -> Expr:
    """Read the tokens a sentence's {value} slot captured."""
    parser = _Parser(tokens, line)
    try:
        return parser.whole()
    except _Stuck as stuck:
        raise _explain(tokens, line, stuck) from None


def _explain(tokens: list[Token], line: SourceLine, stuck: _Stuck) -> AlankarError:
    span = (tokens[0].span[0], tokens[-1].span[1])
    written = line.span(tokens)
    has_maths = any(t.kind is TokenKind.WORD and t.value in OPERATOR_WORDS for t in tokens) or \
        any(t.kind in (TokenKind.LEFT_BRACKET, TokenKind.RIGHT_BRACKET) for t in tokens)

    if stuck.missing == ", otherwise":
        return AlankarError(
            "A value with 'if' in it needs ', otherwise' and the other value.", at=line,
            why="It chooses between two values, so it needs both.",
            fix="For example: '\"adult\" if age is at least 18, otherwise \"minor\"'.", span=span,
        )
    if stuck.missing == "replaced by":
        return AlankarError(
            "After 'with', I expected 'replaced by' or 'decimal places'.", at=line,
            why="'with' after a value changes it in one of those two ways.",
            fix="For example: 'name with \"a\" replaced by \"b\"', or 'price with 2 decimal places'.", span=span,
        )
    if has_maths and stuck.at >= len(tokens) and stuck.missing == ")":
        return AlankarError(
            "A round bracket is opened but never closed.",
            at=line, why="Every ( needs a ) after the maths it groups.",
            fix="Add a ) where the group ends.", span=span,
        )
    if has_maths and stuck.at >= len(tokens):
        last = tokens[-1].text
        return AlankarError(
            f"Something is missing after '{last}'.",
            at=line, why=f"'{last}' needs a value after it.",
            fix=f"Put a number or a name after '{last}', for example '{written} 1'.",
            span=(tokens[-1].span[0], tokens[-1].span[1]),
        )
    if has_maths and stuck.missing:
        found = tokens[stuck.at]
        return AlankarError(
            f"I expected '{stuck.missing}' before '{found.text}'.",
            at=line, why="This maths is written in a fixed order of words.",
            fix=_shape_hint(tokens), span=found.span,
        )
    if has_maths:
        found = tokens[stuck.at]
        return AlankarError(
            f"I can't work out the value '{written}'.",
            at=line, why=f"I got stuck at '{found.text}'. Maths goes between numbers, names or text, "
                         "for example 'a plus b' or 'price times 2'.",
            fix="Check for a missing or extra word.", span=found.span,
        )
    quoted = '"' + written.replace('"', "") + '"'
    return AlankarError(
        f"I can't work out the value '{written}'.",
        at=line,
        why="A value must be text in double quotes, a number, or a name.",
        fix=f"If you meant these words to be shown as they are, put them in double quotes: {quoted}.",
        span=span,
        fixes=[Fix(f"Put {quoted} in double quotes", quoted)],
    )


def _shape_hint(tokens: list[Token]) -> str:
    words = [t.value for t in tokens if t.kind is TokenKind.WORD]
    if "sum" in words:
        return "Write it as 'the sum of a and b'."
    if "remainder" in words:
        return "Write it as 'the remainder of a divided by b'."
    if "divided" in words:
        return "Write it as 'a divided by b'."
    if "joined" in words:
        return "Write it as 'a joined with b'."
    return "Check the order of the words."

"""The sentence tree: the agreed shape handed from the Reader to the Checker.

The Reader fills these in. The Checker reads them and fills in each value's
`kind`. Nothing else crosses the boundary between the two stages.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..kinds import AnyKind, Kind
from .lexer import SourceLine


# --- Values (expressions) ---------------------------------------------------

@dataclass
class Expr:
    line: SourceLine
    kind: AnyKind | None = field(default=None, kw_only=True)         # filled in by the Checker
    span: tuple[int, int] | None = field(default=None, kw_only=True)  # columns in the line


@dataclass
class TextLiteral(Expr):
    value: str


@dataclass
class NumberLiteral(Expr):
    value: int | float
    written: str | None = field(default=None, kw_only=True)  # as written (0.10), for exact decimals


@dataclass
class NameRef(Expr):
    name: str


@dataclass
class BinaryOp(Expr):
    """Two values joined by an operator: plus, minus, times, divide, remainder or join."""
    op: str
    left: Expr
    right: Expr
    word: str = ""  # the operator as written, e.g. "divided by", for messages
    worked_out: int | None = field(default=None, kw_only=True)  # a huge answer worked out while building


@dataclass
class Negate(Expr):
    """'minus 5': the value with its sign turned around."""
    operand: Expr


@dataclass
class YesNoLiteral(Expr):
    """yes, no (or true, false)."""
    value: bool


@dataclass
class ChannelLiteral(Expr):
    """'a channel': a new, empty channel."""


@dataclass
class NextMessage(Expr):
    """'the next message from results': takes the value sent first, waiting for one if it is empty."""
    channel: Expr


@dataclass
class NextKey(Expr):
    """'the next key pressed': waits for a key, and gives the letter typed, or the key's name ("enter", "up")."""


@dataclass
class BuildingFor(Expr):
    """'building for arduino': yes when the program is being built for that kind of computer. It is decided while
    building, so 'if building for windows:' leaves the other steps out of the program altogether."""
    target: str


TARGETS = ("windows", "linux", "web", "arduino", "bare metal")


@dataclass
class PinIsOn(Expr):
    """'pin 2 is on' (or 'is off'): whether a board's pin is getting a signal."""
    pin: Expr
    on: bool = True


@dataclass
class BoardPin(Expr):
    """A pin named the same way on every board: 'the built-in light', 'analogue input 1'. The board's description
    file (alankar/boards) says which pin it is."""
    how: str                        # built-in light, analogue input
    number: Expr | None = None      # analogue input 1


@dataclass
class PinReading(Expr):
    """'the voltage on pin 34', 'the reading on analogue input 1' (0 to 1), 'the temperature from the sensor on
    analogue input 1' (a thermistor, in degrees Celsius)."""
    what: str                       # voltage, reading, temperature
    pin: Expr


@dataclass
class FreeMemory(Expr):
    """'the free memory': how many bytes of the board's memory are free (to check a program's use doesn't grow).
    On bare metal, Alankar OS's memory manager's; there 'the used memory' (used) is how many are in use."""
    used: bool = False


@dataclass
class CCall(Expr):
    """'abs of minus 5': a C function, used with its values."""
    function: object  # a CFunction (alankar/cfunctions.py)
    arguments: list


@dataclass
class ListLiteral(Expr):
    """'a list of 70, 85, 90', or 'an empty list' (no items)."""
    items: list[Expr]


@dataclass
class Length(Expr):
    """'the length of scores': how many items a list has, or how many letters a text has."""
    operand: Expr


@dataclass
class Item(Expr):
    """'item 2 of scores': one item of a list, counting from 1. then: the fields read from that item, when
    'item 2 of planets's x' turns out to mean (item 2 of planets)'s x (the Checker decides, by kinds)."""
    position: Expr
    items: Expr
    then: list = field(default_factory=list, kw_only=True)


@dataclass
class RecordLiteral(Expr):
    """'a person with name "Asha" and age 20'."""
    type_name: str
    fields: list[tuple[str, Expr, tuple[int, int]]]  # each field's name, value, and where its name is


@dataclass
class FieldRef(Expr):
    """'student's name'. shorthand: a field named on its own after 'whose' and 'and'/'or' ('every student whose
    marks are more than 80 and paid is yes'), which the checker makes sure isn't also another name."""
    record: Expr
    field: str
    field_span: tuple[int, int]
    shorthand: bool = field(default=False, kw_only=True)


@dataclass
class ChoiceLiteral(Expr):
    """'red', where 'light is one of red, amber, green'."""
    choice: str
    option: str


@dataclass
class TextChange(Expr):
    """'x in capitals', 'x in small letters', 'x without the spaces around it' (op: upper, lower, trim)."""
    op: str
    text: Expr


@dataclass
class Replace(Expr):
    """'x with "c" replaced by "b"': every "c" becomes "b"."""
    text: Expr
    old: Expr
    new: Expr


@dataclass
class DecimalPlaces(Expr):
    """'price with 2 decimal places': the number as text, rounded to that many places."""
    number: Expr
    places: Expr


@dataclass
class Split(Expr):
    """'split line by commas': a list of the pieces of a text. mode: plain, words or lines."""
    text: Expr
    separator: Expr
    mode: str = "plain"


@dataclass
class NumberIn(Expr):
    """'the number in "42"': the number a text holds. Fails if it holds something else."""
    text: Expr


@dataclass
class RandomWhole(Expr):
    """'a random whole number from 1 to 6' (both ends can come up)."""
    low: Expr
    high: Expr


@dataclass
class RandomItem(Expr):
    """'a random item of scores'."""
    items: Expr


@dataclass
class Call(Expr):
    """Using a taught sentence: 'double 21' (argument 21), or 'say hello' (no argument).
    'greet "Asha" with greeting "Hi"' also gives a named value; 'apply action to 5' uses the sentence a name
    holds (via)."""
    name: str
    argument: Expr | None
    named: list = field(default_factory=list, kw_only=True)  # (name, value, where the name is)
    via: Expr | None = field(default=None, kw_only=True)
    instance: str | None = field(default=None, kw_only=True)  # which instance it uses, from the Checker
    dispatch: list | None = field(default=None, kw_only=True)  # (tag, instance) for each kind of a variant


@dataclass
class OrIfNothing(Expr):
    """'student's home's city, or "unknown" if nothing': the value, or the other one when it is nothing."""
    value: Expr
    default: Expr


@dataclass
class OptionLiteral(Expr):
    """'a circle' where 'a shape is a circle with radius, or ...': in 'when it is a circle:' and 'if thing is a
    circle:' it asks which kind a value is; on its own it makes one with no fields."""
    variant: str
    option: str


@dataclass
class SentenceRef(Expr):
    """A taught sentence named as a value, without using it: the 'double' in 'action is double'."""
    name: str


@dataclass
class Take(Expr):
    """'take the first item from queue': the item, which is also taken out of the list.
    which: first, last, smallest or largest (by a record field, if given)."""
    which: str
    items: Expr
    field: str | None = None


@dataclass
class AsHuge(Expr):
    """'x as a huge number': a whole number that can grow to any number of digits."""
    operand: Expr


@dataclass
class MatrixLiteral(Expr):
    """'a matrix of (1, 2), (3, 4)': its rows."""
    rows: list[list[Expr]]


@dataclass
class Imaginary(Expr):
    """'4i': a number times i, the square root of minus 1."""
    value: int | float


@dataclass
class ComplexPart(Expr):
    """'the real part of z', 'the imaginary part of z'."""
    operand: Expr
    imaginary: bool


@dataclass
class Matches(Expr):
    """'email matches the pattern "*@*.*"', 'x matches the regular expression "[0-9]+"' (negated: 'does not
    match'); find_all: 'the matches of the regular expression "[0-9]+" in text', a list of text."""
    text: Expr
    pattern: Expr
    regular: bool
    negated: bool = False
    find_all: bool = False
    dfa: object = field(default=None, kw_only=True)  # the pattern as a table, from the Checker


@dataclass
class FolderFiles(Expr):
    """'this folder', 'the folder "data"': the names of the files in a folder, as a list of text."""
    path: Expr


@dataclass
class PathExists(Expr):
    """'the file notes.txt exists', 'the folder "data" exists': yes or no."""
    path: Expr
    folder: bool


@dataclass
class Bytes(Expr):
    """'the bytes of "hi"' (a list of whole numbers from 0 to 255, as UTF-8), or 'the text from the bytes data'
    (back the other way: to_text)."""
    operand: Expr
    to_text: bool = False


@dataclass
class TypedWords(Expr):
    """'the words typed after the program's name': the command-line arguments, as a list of text."""


@dataclass
class Setting(Expr):
    """'the setting PATH from the environment': text, or nothing if there is no such setting."""
    name: str


@dataclass
class InBase(Expr):
    """'x in hexadecimal': a whole number written in another base, as text."""
    number: Expr
    base: int


@dataclass
class KindOf(Expr):
    """'the kind of total': the kind of a value, as text ("whole number")."""
    operand: Expr


@dataclass
class FieldsOf(Expr):
    """'the fields of student': the names of a record's fields, as a list of text."""
    operand: Expr


@dataclass
class NothingLiteral(Expr):
    """nothing: no value at all."""


@dataclass
class Compare(Expr):
    """'a is more than b': op is one of is, is not, more, less, at least, at most."""
    op: str
    left: Expr
    right: Expr
    word: str = ""  # as written, e.g. "is at least"


@dataclass
class Every(Expr):
    """'every score in scores that is more than 50', 'every student whose marks are more than 80': the items
    for which the condition is yes (all of them if there is no condition). Without 'in', the records remembered."""
    name: str
    source: Expr | None
    condition: Expr | None


@dataclass
class CopyOf(Expr):
    """'a copy of player': a value of its own, with copies of everything inside it, so changing it changes
    nothing else (a taught sentence works on the real thing it is given; given a copy, it changes the copy)."""
    operand: Expr


@dataclass
class AsJson(Expr):
    """'student as JSON': the value written as JSON text."""
    operand: Expr


@dataclass
class DateLiteral(Expr):
    """'15 March 2024', as days since 1 January 1970."""
    days: int


@dataclass
class DateNow(Expr):
    """'today' (a date) or 'the time now' (text, '14:05')."""
    what: str


@dataclass
class DatePart(Expr):
    """'the day of the week of d', 'the day of d', 'the month of d', 'the year of d' (part: weekday, day, month, year)."""
    part: str
    date: Expr


@dataclass
class Days(Expr):
    """'3 days' or '2 weeks' after a date: a number of days (per is 1 or 7)."""
    count: Expr
    per: int = 1


@dataclass
class DaysBetween(Expr):
    """'the number of days from a to b'."""
    first: Expr
    last: Expr


@dataclass
class MathsFunction(Expr):
    """'the square root of 16', 'the sine of 30 degrees', 'the logarithm of 100', ... (name: sqrt, sin, ...)."""
    name: str
    operand: Expr
    radians: bool = False


@dataclass
class Round(Expr):
    """'x rounded' (nearest whole number), 'x rounded up', 'x rounded down', 'x rounded to 2 decimal places'."""
    operand: Expr
    how: str  # nearest, up, down, places
    places: Expr | None = None


@dataclass
class CountEach(Expr):
    """'count each word in words': a table from each different item to how many times it is there."""
    items: Expr


@dataclass
class BuildList(Expr):
    """'a list of number times number for each number in numbers': one new item for each item."""
    each: Expr
    name: str
    source: Expr
    together: bool = field(default=False, kw_only=True)  # 'at the same time': items shared out among the cores


@dataclass
class ListTotal(Expr):
    """'the sum of scores' (a whole list added up), or 'the average of scores' (average=True)."""
    items: Expr
    average: bool = False


@dataclass
class Sort(Expr):
    """'numbers sorted from smallest to largest', 'students sorted by name': a sorted copy."""
    items: Expr
    field: str | None
    largest_first: bool = False


@dataclass
class Position(Expr):
    """'the position of 2 in numbers': where it first is, counting from 1; 0 if it isn't there."""
    item: Expr
    items: Expr


@dataclass
class Slice(Expr):
    """'items 2 to 3 of numbers': a new list of those items (counting from 1, both ends included)."""
    first: Expr
    last: Expr
    items: Expr


@dataclass
class SetLiteral(Expr):
    """'a set of "red", "blue"' (repeats are left out), or 'an empty set'."""
    items: list[Expr]


@dataclass
class TableLiteral(Expr):
    """'a table of "pen" to 15, "book" to 120', or 'an empty table' (no entries)."""
    entries: list[tuple[Expr, Expr]]


@dataclass
class Lookup(Expr):
    """'prices for "pen"': the value a table has for a key. Fails if it has none."""
    table: Expr
    key: Expr


@dataclass
class KeysOf(Expr):
    """'the keys of prices' (values: False) or 'the values of prices' (values: True), as a list."""
    table: Expr
    values: bool = False


@dataclass
class WholePart(Expr):
    """'the whole part of 7 divided by 2' is 3: the number without what comes after the decimal point."""
    operand: Expr


@dataclass
class Choose(Expr):
    """'"adult" if age is at least 18, otherwise "minor"': one of two values. Only the chosen one is worked out."""
    when_yes: Expr
    condition: Expr
    when_no: Expr


@dataclass
class Logic(Expr):
    """'a and b', 'a or b': both sides are yes or no. The right side is only worked out if needed."""
    op: str
    left: Expr
    right: Expr


@dataclass
class Not(Expr):
    """'not a': yes becomes no, and no becomes yes."""
    operand: Expr


# --- Sentences --------------------------------------------------------------

@dataclass
class Show:
    line: SourceLine
    value: Expr
    new_line: bool = True  # (no: 'show key without a new line', or 'rub out the last letter shown')


@dataclass
class Set:
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    value: Expr
    kind: AnyKind | None = field(default=None, kw_only=True)  # the name's kind, filled in by the Checker
    path: list[str] = field(default_factory=list, kw_only=True)  # student's age: name 'student', path ['age']
    constant: bool = field(default=False, kw_only=True)  # 'days is always 7'
    into_set: bool = field(default=False, kw_only=True)  # 'add "green" to colours', where colours is a set
    into_list_box: bool = field(default=False, kw_only=True)  # 'add "Tea" to basket', where basket is a list control
    into_document: bool = field(default=False, kw_only=True)  # 'add the heading "Invoice" to report' (a document)
    document_op: str = field(default="", kw_only=True)  # (which part, and what it is given: set by the Checker)
    document_values: list = field(default_factory=list, kw_only=True)


@dataclass
class Ask:
    """Ask the person using the program for one or more answers."""
    line: SourceLine
    names: list[tuple[str, tuple[int, int]]]  # each name and where it is written
    question: Expr | None = None              # None: the name itself is the question
    kinds: list[Kind] = field(default_factory=list, kw_only=True)  # each answer's kind, from the Checker
    asked_as: str | None = field(default=None, kw_only=True)  # 'as a whole number': "whole", "decimal", "exact"


@dataclass
class If:
    """Do `body` when the condition is yes; otherwise do `otherwise` (if there is one).
    'otherwise if' becomes an If inside `otherwise`, marked `chained`."""
    line: SourceLine
    condition: Expr
    body: list = field(default_factory=list)
    otherwise: list | None = None
    chained: bool = False


@dataclass
class Otherwise:
    """'otherwise:' or 'otherwise if ...:'. Only the Reader sees this: it is attached to the If above it."""
    line: SourceLine
    condition: Expr | None
    body: list = field(default_factory=list)


@dataclass
class Repeat:
    """Do `body` a number of times."""
    line: SourceLine
    count: Expr
    body: list = field(default_factory=list)


@dataclass
class While:
    """Do `body` again and again while the condition is yes (checked before each time round)."""
    line: SourceLine
    condition: Expr
    body: list = field(default_factory=list)


@dataclass
class Stop:
    """Leave the loop straight away."""
    line: SourceLine


@dataclass
class Skip:
    """Go straight on to the next time round the loop."""
    line: SourceLine


@dataclass
class AddToEnd:
    """'add 5 to the end of scores': the list grows by one item."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    value: Expr
    kind: AnyKind | None = field(default=None, kw_only=True)  # the list's kind, from the Checker
    target: Expr | None = field(default=None, kw_only=True)   # the list: a name, or a field such as team's scores
    at_start: bool = field(default=False, kw_only=True)       # 'add 0 to the start of queue'


@dataclass
class ForEach:
    """'for each score in scores:': do `body` once for every item, with the item under `name`."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    items: Expr
    body: list = field(default_factory=list)
    item_kind: Kind | None = field(default=None, kw_only=True)  # from the Checker
    together: bool = field(default=False, kw_only=True)  # ', at the same time': items shared out among the cores


@dataclass
class Variant:
    """'a shape is a circle with radius, or a square with side'."""
    line: SourceLine
    name: str
    options: list[tuple[str, list[str], tuple[int, int]]]  # each kind, its fields, where it is written


@dataclass
class Choices:
    """'light is one of red, amber, green': a new kind with these choices."""
    line: SourceLine
    name: str
    options: list[tuple[str, tuple[int, int]]]


@dataclass
class Depending:
    """'depending on day:' followed by 'when it is ...:' cases and maybe 'otherwise:'."""
    line: SourceLine
    subject: Expr
    body: list = field(default_factory=list)  # When sentences, the last may be an otherwise (values None)


@dataclass
class When:
    """'when it is 3:', 'when it is 6 or 7:', 'when it is from 90 to 100:'; values None means 'otherwise:'."""
    line: SourceLine
    values: list[Expr] | None
    ranges: list[tuple[Expr, Expr]] = field(default_factory=list)
    body: list = field(default_factory=list)


@dataclass
class Try:
    """'try to <sentence>; if that fails:' with the steps for when it fails as its body."""
    line: SourceLine
    attempt: "Sentence"
    body: list = field(default_factory=list)


@dataclass
class FailWith:
    """'fail with "Not enough money"'."""
    line: SourceLine
    message: Expr


@dataclass
class MakeSure:
    """'make sure total is more than 0': stop the program if it isn't true."""
    line: SourceLine
    condition: Expr


@dataclass
class WriteFile:
    """'write total to the file result.txt' (or add ... to the end of the file)."""
    line: SourceLine
    value: Expr
    path: Expr
    append: bool = False


@dataclass
class ReadFile:
    """'read the file notes.txt and call it notes'."""
    line: SourceLine
    path: Expr
    name: str
    name_span: tuple[int, int]


@dataclass
class WriteFile:
    """'write total to the file result.txt' (or add ... to the end of the file)."""
    line: SourceLine
    value: Expr
    path: Expr
    append: bool = False


@dataclass
class ReadFile:
    """'read the file notes.txt and call it notes'."""
    line: SourceLine
    path: Expr
    name: str
    name_span: tuple[int, int]


@dataclass
class Wait:
    """'wait 1 second'."""
    line: SourceLine
    seconds: Expr


@dataclass
class ForRange:
    """'for each number from 1 to 5:' (both ends included), or 'from 10 down to 1:'."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    start: Expr
    end: Expr
    down: bool = False
    body: list = field(default_factory=list)


@dataclass
class TestThat:
    """'test that double 21 is 42': checked by 'alankar test', skipped by 'alankar run'."""
    line: SourceLine
    condition: Expr


@dataclass
class Remember:
    """'remember a student with name "Asha" and marks 88'."""
    line: SourceLine
    value: Expr


@dataclass
class Forget:
    """'forget every student whose marks are less than 40': the records remembered, without those."""
    line: SourceLine
    value: Expr                     # an Every, without 'in'


@dataclass
class KeepRemembered:
    """'keep what is remembered': records last after the program ends, in a database (ALANKAR_DATABASE).
    encryption: "encrypted" or "unencrypted" if the sentence says so ('keep what is remembered, encrypted'), else
    None (then a healthcare program's records are kept encrypted: alankar/bridges/healthcare/records.py)."""
    line: SourceLine
    encryption: str | None = None


@dataclass
class Remove:
    """'remove "red" from colours'."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    target: Expr
    value: Expr
    kind: AnyKind | None = field(default=None, kw_only=True)


@dataclass
class SetEntry:
    """'set prices for "pen" to 20': give a table a value for a key (a new key is added)."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    table: Expr
    key: Expr
    value: Expr
    kind: AnyKind | None = field(default=None, kw_only=True)  # the table's kind, from the Checker


@dataclass
class GetPage:
    """'get the page at "https://example.com"' (and call it home; otherwise it is called page). sending: 'send
    booking to the page at "/book"', which sends a value there (a record, list or table as JSON; text as it is)
    and names the answer the same way."""
    line: SourceLine
    address: Expr
    name: str
    name_span: tuple[int, int]
    sending: Expr | None = None


@dataclass
class KeepRecord:
    """'keep a record of what happens' (in the file app.log)."""
    line: SourceLine
    path: Expr | None


@dataclass
class RecordLine:
    """'record "The order was sent"'."""
    line: SourceLine
    value: Expr


@dataclass
class RunProgram:
    """'run the program "cmd /c echo hi"' (and call it printed: what it shows, as text)."""
    line: SourceLine
    command: Expr
    name: str | None
    name_span: tuple[int, int] | None


@dataclass
class FileAction:
    """'make the folder "reports"' (action make_folder), 'delete the file old.txt' (delete_file: to the Recycle Bin;
    '... permanently': delete_file_permanently), 'copy the file "a.jpg" to "sorted/a.jpg"' (copy_file: target is
    where the copy goes; never over a file already there, unless '..., replacing it': copy_file_replacing)."""
    line: SourceLine
    action: str
    path: Expr
    target: Expr | None = None
    planned: bool = field(default=False, kw_only=True)  # inside 'plan these changes:' (from the Checker)


@dataclass
class Measure:
    """'measure how long this takes:' (and call it seconds), with the steps to time as its body."""
    line: SourceLine
    name: str | None
    name_span: tuple[int, int] | None
    body: list = field(default_factory=list)


@dataclass
class UseMode:
    """'use strict mode', 'use exact decimals', 'use wrapping maths': how the whole program works."""
    line: SourceLine
    mode: str


@dataclass
class Power:
    """'restart the computer', 'switch the computer off' (bare metal only)."""
    line: SourceLine
    restart: bool


@dataclass
class StopProgram:
    """'stop the program with code 3'."""
    line: SourceLine
    code: Expr | None


@dataclass
class Use:
    """'use the sentences from shapes.alk'."""
    line: SourceLine
    path: str


@dataclass
class UseC:
    """'use the C function abs' (from a file: where it is, found next to the program)."""
    line: SourceLine
    function: object  # a CFunction
    path: object = None  # the .obj or .lib file, or None for the C library


@dataclass
class TurnPin:
    """'turn pin 13 on' (or off)."""
    line: SourceLine
    pin: Expr
    on: bool


@dataclass
class MachineCode:
    """'run these machine instructions:' with x86-64 instructions (in Intel syntax) below it, kept as written:
    each is (its line number, its text). Names in braces ({total}) are whole-number names they use."""
    line: SourceLine
    instructions: list
    body: list = field(default_factory=list)


@dataclass
class CCallSentence:
    """A C function used on its own line, its answer (if any) not needed: 'srand of 42'."""
    line: SourceLine
    call: CCall


@dataclass
class KeepPrivate:
    """'keep total private to this file'."""
    line: SourceLine
    name: str


@dataclass
class Freeze:
    """'freeze scores': from here on, scores can't be changed."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]


@dataclass
class Unpack:
    """'first and rest are the parts of numbers', 'x and y are the items of point'."""
    line: SourceLine
    names: list[tuple[str, tuple[int, int]]]
    value: Expr
    rest: bool  # "parts": the last name takes the rest of a list
    kinds: list = field(default_factory=list, kw_only=True)  # each name's kind, from the Checker


@dataclass
class Teach:
    """'to double a number:': teaches the sentence 'double', whose input is called 'number'."""
    line: SourceLine
    name: str                       # the sentence's words, e.g. "double" or "say hello to"
    param: str | None               # the name its input goes by inside, or None if it takes none
    param_span: tuple[int, int] | None
    body: list = field(default_factory=list)
    options: list = field(default_factory=list)  # named inputs: (name, the value used when left out or None, span)
    # Filled in by the Checker:
    param_kind: AnyKind | None = field(default=None, kw_only=True)
    result_kind: AnyKind | None = field(default=None, kw_only=True)  # None: it gives nothing back
    maybe_nothing: set[str] = field(default_factory=set, kw_only=True)
    called: bool = field(default=False, kw_only=True)
    # Filled in before checking: which inputs its steps change ('new': given a new value, which goes back into the
    # name, field or item it was given; 'inside': changed inside, like a field of a record or the items of a list).
    changes: dict = field(default_factory=dict, kw_only=True)


@dataclass
class GiveBack:
    """'give back number times 2': leave the taught sentence, handing back an answer."""
    line: SourceLine
    value: Expr


@dataclass
class Send:
    """'send total to results' (or 'to the results channel')."""
    line: SourceLine
    value: Expr
    channel: Expr
    kind: AnyKind | None = field(default=None, kw_only=True)  # the channel's kind, from the Checker


@dataclass
class PauseHere:
    """'pause here': the debugger pauses on this line."""
    line: SourceLine


@dataclass
class ShowMe:
    """'show me the value of total': shows 'total is 5'."""
    line: SourceLine
    value: Expr


@dataclass
class Pretend:
    """'while testing, pretend the file notes.txt says "hi"' (what: file, page or ai; key: which one, or None
    for the AI's answer to any question)."""
    line: SourceLine
    what: str
    key: Expr | None
    value: Expr


@dataclass
class AskAI:
    """'ask the AI "..."' (and call it reply; otherwise it is called answer)."""
    line: SourceLine
    question: Expr
    name: str
    name_span: tuple[int, int]


@dataclass
class ChangeItem:
    """'change item 2 of numbers to 5', or 'change item 3 of planets's x to 4.5' (path: the fields, which the
    Checker finds by kinds, as for Item)."""
    line: SourceLine
    item: "Item"
    value: Expr
    name: str = ""                                            # the list's name (for freeze, ...)
    name_span: tuple | None = None
    kind: AnyKind | None = field(default=None, kw_only=True)  # what is changed, from the Checker


@dataclass
class Together:
    """'do these at the same time:': each step of its body runs in a thread of its own."""
    line: SourceLine
    body: list = field(default_factory=list)


@dataclass
class Meanwhile:
    """'start getting the page at x, and meanwhile:': the sentence runs in a thread of its own while the
    body runs here; then the program waits for it."""
    line: SourceLine
    started: "Sentence"
    body: list = field(default_factory=list)


@dataclass
class GiveEach:
    """'give each count': inside a taught sentence, hands back one value of many, when it is asked for
    (the sentence is then used like a list: 'for each number in count up to 3:')."""
    line: SourceLine
    value: Expr


# --- Windows and buttons ----------------------------------------------------------------------------------
# A window and the controls in it are made by sentences at the left edge of the program, so the program knows
# them all before it runs: each has a name, and a number of its own (given by the Checker) the running program
# knows it by. The steps under 'when ... is clicked:' run each time it happens, after the program's other steps,
# until the last window is closed.

CONTROLS = ("button", "text box", "label", "list", "menu", "menu item", "row of buttons", "heading", "picture")


@dataclass
class CreateWindow:
    """'create a window called Calculator' (showing "My calculator"), (, 320 by 460)."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    title: Expr | None = None
    width: Expr | None = None
    height: Expr | None = None


@dataclass
class AddControl:
    """'add a button called equals showing "="', 'add a text box called display', 'add a list called basket',
    'add a row of buttons showing "7", "8", "9" and "+"', 'add a menu called file with clear and quit'."""
    line: SourceLine
    what: str                       # one of CONTROLS
    name: str | None                # (a row of buttons has no name: 'when a button is clicked:' handles them)
    name_span: tuple[int, int] | None
    text: Expr | None = None        # 'showing ...'
    texts: list = field(default_factory=list)   # a row of buttons: what each shows
    items: list = field(default_factory=list)   # a menu: (name, span) of each item
    window: str | None = None       # 'to Calculator' (otherwise the window made last)
    window_span: tuple[int, int] | None = None


@dataclass
class WhenEvent:
    """'when equals is clicked:', 'when basket is chosen:', 'when display is changed:', 'when a button is
    clicked:' (any button without steps of its own; the name 'button' holds the text it shows)."""
    line: SourceLine
    name: str | None                # None: any button
    name_span: tuple[int, int] | None
    event: str                      # clicked, chosen, changed
    body: list = field(default_factory=list)


@dataclass
class WindowAction:
    """'close Calculator' (a window), 'clear basket' (a list's items, or the text of a text box or label)."""
    line: SourceLine
    action: str                     # close, clear
    name: str
    name_span: tuple[int, int]


@dataclass
class BoardAction:
    """A board doing something: 'dim the light on pin 5 to 40 percent', 'set pin 25 to 1.5 volts', 'sleep deeply
    for 10 minutes', I2C and SPI, 'send ... over serial', Wi-Fi, Bluetooth."""
    line: SourceLine
    action: str                     # dim, volts, sleep, i2c read, i2c write, spi, serial, bluetooth, wifi, post,
    #                                 advertise
    values: dict                    # its values by role: pin, percent, volts, seconds, count, register, address,
    #                                 value, network, password, url, name
    name: str | None = None         # 'and call it data'
    name_span: tuple[int, int] | None = None


@dataclass
class BoardEvent:
    """Steps that run each time something happens on a board, after the program's other steps: 'every 2 seconds:',
    'when pin 4 goes high:', 'when a line comes in over serial:' (the name line holds it), 'when a phone
    connects:'."""
    line: SourceLine
    event: str                      # every, pin, serial, phone connects, phone disconnects
    value: Expr | None = None       # every: how many milliseconds; pin: which pin
    high: bool = True               # pin: goes high (or low)
    body: list = field(default_factory=list)


@dataclass
class AiValue(Expr):
    """A value from the AI pillar (alankar/bridges/torch/pillar.py): 'the handwritten digits for training',
    'a data set from rows and answers', 'the accuracy of reader on testing', 'where networks run'.
    op names the operation; values are what it is given, in order."""
    op: str
    values: list = field(default_factory=list)
    which: str = ""  # for the handwritten digits: "training" or "testing"


@dataclass
class ScienceValue(Expr):
    """A value of the science and mathematics pillar (alankar/bridges/science/pillar.py): 'the derivative of f',
    'f factored', 'the solutions of x squared is 2', 'a satellite from tle', 'the passes of iss over here from a to
    b'. op names the operation; values are what it is given, in order (None: left out, as the symbol in 'the
    derivative of f' when f has only one)."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class DesignValue(Expr):
    """A value of the design and 3D pillar (alankar/bridges/design/pillar.py): 'a box 10 by 20 by 5 millimetres',
    'the volume of part', 'part moved up by 5'. op names the operation; values are what it is given, in order,
    lengths already in millimetres."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class SystemValue(Expr):
    """A value of the system and device pillar (alankar/bridges/system/pillar.py): 'the computer's processor', 'the
    computer's memory', 'the running programs'. op names the operation; values are what it is given, in order."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class SecurityValue(Expr):
    """A value of the security and encryption pillar (alankar/bridges/security/pillar.py): 'encrypt "hi" with the
    password p', 'a new key pair', 'the SHA-256 of "abc"'. op names the operation; values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class SecurityStep:
    """A sentence of the security and encryption pillar: 'encrypt the file "notes.txt" with the password p',
    'save keys's private key to "me.key" with the password p'."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class SignalValue(Expr):
    """A value of the signals pillar (alankar/bridges/signals/pillar.py): 'a recording of 3 seconds from the
    microphone', 'a tone of 440 hertz for 2 seconds', 'the events in clip'. op names the operation; values are what
    it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class MapValue(Expr):
    """A value of the maps and location pillar (alankar/bridges/maps/pillar.py): 'the place "Paris"', 'the distance
    from a to b', 'the route from a to b', 'the places in "walk.gpx"'. op names the operation; values are what it is
    given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class CloudValue(Expr):
    """A value of the cloud pillar (alankar/bridges/cloud/pillar.py): 'a cloud copy of "notes.txt"', 'the cloud
    files', 'a cloud function from "word_count.alk"', 'the result of counter on f', 'everything Alankar made in the
    cloud'. op names the operation; values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class CloudStep:
    """A sentence of the cloud pillar: 'clean up the cloud' ('save f to "copy.txt"' is read as the AI pillar's
    'save', and becomes this pillar's when f is a cloud file)."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class MusicValue(Expr):
    """A value of the sound and music pillar (alankar/bridges/music/pillar.py): 'a note "A4" for 2 beats', 'a tune
    "C4 D4 E4:2"', 'clip faded out over 2 seconds', 'the pitch of clip'. op names the operation; values are what it
    is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class JsonValue(Expr):
    """Reading JSON (alankar/bridges/json_reading/pillar.py): 'the JSON in page' (op "read"), 'data as a list of
    numbers' (op "as", how "Ld": the bridge's letters for what to make), 'data is null' (op "is null" or "is not
    null"). Reading inside a JSON value ('data's name', 'item 2 of data', 'for each', 'the length of', 'the fields
    of', 'the kind of') uses the ordinary sentences, which the checker sees are given a JSON value."""
    op: str
    values: list = field(default_factory=list)
    how: str = ""


@dataclass
class SignalStep:
    """A sentence of the signals pillar: 'stop listening' ('save clip to "clip.wav"' is read as the AI pillar's
    'save', and becomes the signals pillar's when clip is a sound)."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class HealthValue(Expr):
    """A value of the healthcare pillar (alankar/bridges/healthcare/pillar.py): 'a heart signal from "100.hea"',
    'the beats in ecg', 'the heart rate of ecg'. op names the operation; values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class VisionValue(Expr):
    """A value of the images and vision pillar (alankar/bridges/vision/pillar.py): 'a picture from "photo.jpg"',
    'photo resized to 640 by 480', 'the faces in photo', 'the things in photo', 'the text in photo'. op names the
    operation; values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class SpeechValue(Expr):
    """A value of the speech and language pillar (alankar/bridges/speech/pillar.py): 'the words in clip', 'note
    translated into Hindi', 'the speech of note', 'the command in heard out of commands'. op names the operation;
    values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class SpeechStep:
    """A sentence of the speech and language pillar: 'read note aloud', 'read note aloud in Hindi' ('play clip' with a sound
    is read as the games pillar's 'play', and becomes this pillar's when clip is a sound)."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class AutoValue(Expr):
    """A value of the automation pillar (alankar/bridges/automation/pillar.py): 'the window titled "Order form"',
    'the text showing in editor', 'the text in the box "Total" of form', 'the controls in form'; and what 'open the
    program "notepad" and call it editor' gives editor."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class AutoStep:
    """A sentence of the automation pillar: 'type "Hi" into editor', 'fill in form with details', 'click "Save" in
    editor', 'press "ctrl+s" in editor', 'close the program window editor', 'undo the changes in "changes.undo"'.
    op names it; values are what it is given."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class FileMove:
    """'move the file "a.jpg" to "Pictures/"' (op move), 'rename the file "b.txt" to "c.txt"' (op rename): only inside
    'plan these changes:'."""
    line: SourceLine
    op: str
    path: Expr
    target: Expr


@dataclass
class Plan:
    """'plan these changes:': the file sentences in its steps are planned, not done; then the plan is shown, the
    person asked, and it is carried out only if they agree, with what was done written to an undo file (undo: ',
    keeping the undo in "tidy.undo"', or None for "changes.undo")."""
    line: SourceLine
    undo: Expr | None = None
    body: list = field(default_factory=list)


@dataclass
class TimeValue(Expr):
    """A value of the time and scheduling pillar (alankar/bridges/scheduling/pillar.py): 'the third Monday of the
    month of d', 'the appointments in the calendar "work.ics"', 'an appointment "Dentist" on d at 9:30am'; and a time
    of day given as text, for a schedule. op names the operation; values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class TimeStep:
    """A sentence of the time and scheduling pillar: 'show a notification "Time for tea"', 'cancel this program's
    schedules'."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class Schedule:
    """Steps that run at set times, after the program's other steps: 'every day at 9am:', 'every Monday at 6pm:', 'on
    the third Monday of each month at 10am:', 'on the 15th of each month at 9am:', 'on 25 December 2026 at 8am:', 'in
    10 minutes:'. kind: daily, weekly, monthly nth, monthly day, once on, once in; values: what it needs (a time of
    day last: minutes since midnight). lasting: ', even after a restart' (kept in Windows Task Scheduler): then its
    steps are a sentence of their own (teach), used by call."""
    line: SourceLine
    kind: str
    values: list = field(default_factory=list)
    lasting: bool = False
    body: list = field(default_factory=list)
    teach: object = None
    call: object = None
    number: int = 0  # (from 1, in the program's order, by the Checker)


@dataclass
class DocumentValue(Expr):
    """A value of the documents and print pillar (alankar/bridges/documents/pillar.py): 'a new document', 'a new sheet
    of 3 by 7 labels', 'the text of the PDF "report.pdf"', 'the printers on this computer'; or a part, written only
    in 'add ... to report': 'the heading "Invoice"', 'the bar chart of sales', 'the picture "logo.png"'. op names the
    operation; values are what it is given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class DocumentStep:
    """A sentence of the documents and print pillar: 'print the PDF "invoice.pdf"' (on the printer ..., to the file
    ...), which asks first."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class RobotValue(Expr):
    """A value of the robotics pillar (alankar/bridges/robotics/pillar.py): 'the distance sensor's reading', 'the
    robot's heading', 'the red ball was found', 'the hand's z'. op names the operation; values are what it is
    given."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class HealthStep:
    """A sentence of the healthcare pillar: 'mark 120, 200 on slice 40 of scan as "a bead"', 'save slice 40 of
    scan to "slice.png"'. values are in the order its operation takes them (pillar.py: OPERATIONS)."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class RobotStep:
    """A sentence of the robotics pillar: 'use the robot "rover"', 'turn motor A forward at half speed', 'move
    forward 2 metres', 'move the hand to 20, 0, 15', 'this must run every 10 milliseconds', and 'when something
    is closer than 10 centimetres:' (with the steps to do when it is, as its body). name: 'read the distance
    sensor and call it gap'."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)
    name: str | None = None
    name_span: tuple[int, int] | None = None
    body: list = field(default_factory=list)
    watcher: int = -1  # 'when something is ...': its number (the checker gives each one its own)


@dataclass
class AllowHardware:
    """'allow hardware changes': the program's first line, letting it make the system and device pillar's safe
    changes."""
    line: SourceLine


@dataclass
class SystemStep:
    """A sentence of the system and device pillar: one that changes the computer ('set the power plan to ...'),
    allowed only in a program that starts with 'allow hardware changes'."""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class DesignStep:
    """A sentence of the design and 3D pillar that changes no name: 'save part as "part.stl"', 'show part in a
    window'. (Sentences that change a shape, such as 'cut a hole ... through the top of part', are read as 'part
    is part with a hole ...': a Set with a DesignValue.)"""
    line: SourceLine
    op: str
    values: list = field(default_factory=list)


@dataclass
class UseSymbols:
    """'use the symbols x and y': names that stand for themselves in algebra, each an expression."""
    line: SourceLine
    names: list  # (name, span)


@dataclass
class AiStep:
    """A sentence of the AI pillar: create, load, save, train or ask a network (see AiValue). name is the
    name it gives a value ('call it guess'), or None."""
    line: SourceLine
    op: str
    values: list
    name: str | None = None
    name_span: tuple[int, int] | None = None
    progress: bool = False  # train ..., showing progress


@dataclass
class GameValue(Expr):
    """A value from the graphics and games pillar (alankar/bridges/games/pillar.py): 'the time since the last
    frame', 'the screen width', ... op names the operation; values are what it is given, in order."""
    op: str
    values: list = field(default_factory=list)


@dataclass
class ColourWords(Expr):
    """A colour written as words where a game wants one: 'sky blue' in 'fill the screen with sky blue'. It is text
    ("sky blue") to the checker; the bridge is given its red, green and blue (rgba: 0xRRGGBBAA)."""
    name: str
    rgba: int


@dataclass
class GameStep:
    """A sentence of the graphics and games pillar: 'create a game window ...', 'close the game window', ... (see
    GameValue)."""
    line: SourceLine
    op: str
    values: list


@dataclass
class GameEvent:
    """Steps that run in a game, after the program's other steps, for as long as its window is open: 'every
    frame:' (event "frame")."""
    line: SourceLine
    event: str                      # frame
    value: object = None
    body: list = field(default_factory=list)


@dataclass
class ServeWebsite:
    """'serve a website on port 8000' (and '... from the folder site'): the program answers browsers from here on."""
    line: SourceLine
    port: Expr
    folder: str | None = None       # the folder whose files it also serves, as written
    everyone: bool = False          # '... to the whole network'; otherwise only this computer can reach it


@dataclass
class WebEvent:
    """The steps that answer one address of a website: 'when someone asks for /orders:' (method GET), 'when someone
    sends a form to /book:' (POST). They run after the program's other steps, each time a request comes."""
    line: SourceLine
    method: str                     # GET or POST
    path: str                       # the address, as written: /orders
    body: list = field(default_factory=list)
    number: int = 0                 # which handler it is (from the Checker), in the order they are written


@dataclass
class TemplateLoop:
    """'{{ for each room in rooms }} ... {{ end }}' in a page."""
    name: str
    source: Expr
    parts: list


@dataclass
class TemplateChoice:
    """'{{ if ... }} ... {{ otherwise }} ... {{ end }}' in a page."""
    condition: Expr
    parts: list
    otherwise: list


@dataclass
class Reply:
    """'reply with ...': answers the request whose steps it is in. how: value (text, or JSON for anything else),
    page (a page file filled in: its parts, from the Checker), file (a file as it is), go (to another address)."""
    line: SourceLine
    how: str
    value: Expr | None = None       # value: what is sent; go: the address
    status: Expr | None = None      # ', status 404'
    file: str = ""                  # page, file: the file, as written
    file_span: tuple[int, int] | None = None
    parts: list = field(default_factory=list)  # page: text, values (made safe) and loops, in order


@dataclass
class PagePart:
    """A piece of a page being filled in ('reply with the page ...'), made by the Checker from the page file: its own
    text as it is (safe: False), or a value made safe to show in a page."""
    line: SourceLine
    value: Expr
    safe: bool = True


@dataclass
class OpenLive:
    """'open a live connection to "ws://localhost:8000/chat" and call it chat'."""
    line: SourceLine
    address: Expr
    name: str
    name_span: tuple[int, int]


@dataclass
class SendEveryone:
    """'send message to everyone at /chat': every live connection to that address of the website."""
    line: SourceLine
    value: Expr
    path: str


@dataclass
class LiveEvent:
    """'when a message arrives from chat:' (a connection the program opened); its steps have the name message."""
    line: SourceLine
    name: str
    name_span: tuple[int, int]
    body: list = field(default_factory=list)


@dataclass
class StopWebsite:
    """'stop the website'."""
    line: SourceLine


@dataclass
class CallSentence:
    """A taught sentence used on its own line: 'greet "Ravi"'."""
    line: SourceLine
    call: Call


Sentence = (Show | Set | Ask | If | Repeat | While | Stop | Skip | AddToEnd | ForEach | Teach | GiveBack
            | CallSentence | Choices | Depending | When | Try | FailWith | MakeSure | WriteFile | ReadFile | Wait | ForRange | SetEntry | Remove | Remember | Forget | KeepRemembered | TestThat | Unpack | Freeze | Variant | Use | KeepPrivate | StopProgram | UseMode | Measure | FileAction | RunProgram | KeepRecord | RecordLine | GetPage | GiveEach | Together | Meanwhile | Send | AskAI | Pretend | PauseHere | ShowMe | UseC | CCallSentence | MachineCode | TurnPin | ChangeItem
            | CreateWindow | AddControl | WhenEvent | WindowAction | BoardAction | BoardEvent | AiStep
            | GameStep | GameEvent | ServeWebsite | WebEvent | Reply | StopWebsite | PagePart | OpenLive | SendEveryone
            | LiveEvent | UseSymbols | DesignStep | Schedule | TimeStep | AutoStep | FileMove | Plan)


@dataclass
class Program:
    sentences: list[Sentence]
    maybe_nothing: set[str] = field(default_factory=set)  # names that may hold nothing (from the Checker)
    changed_by: dict = field(default_factory=dict)  # what each taught sentence does to its inputs (checker/given.py)
    constants: dict = field(default_factory=dict)  # name -> its written-out value, usable in taught sentences
    remembered: dict = field(default_factory=dict)  # 'remember ...': hidden list name -> its kind
    instances: list = field(default_factory=list)  # each taught sentence, once for each set of input kinds
    private: dict = field(default_factory=dict)  # names kept private by files it uses -> that file
    modes: set = field(default_factory=set)
    c_files: list = field(default_factory=list)  # .obj and .lib files with C functions it uses, to link in
    packages: object = None  # the package versions it uses (alankar/packages.py Resolver), for alankar.lock
    controls: list = field(default_factory=list)  # every window and control, in order (from the Checker)
    missing_files: list = field(default_factory=list)  # warnings: pictures and sounds it names that aren't there
    window_handlers: list = field(default_factory=list)  # the 'when ... is clicked:' sentences
    board_handlers: list = field(default_factory=list)  # every 2 seconds:, when pin 4 goes high: (from the Checker)
    schedules: list = field(default_factory=list)  # every day at 9am:, in 10 minutes: (from the Checker)
    game_handlers: list = field(default_factory=list)  # every frame:, when the space key is pressed: (likewise)
    web_handlers: list = field(default_factory=list)  # when someone asks for /orders: (likewise)
    live_handlers: list = field(default_factory=list)  # when a message arrives from chat: (likewise)
    keeps_records: bool = False                   # keep what is remembered: in a database, after the program ends
    folder: str = ""  # the folder the program is in ("" if it wasn't read from a file)
    recording: bool = False  # it keeps a record of what happens (a log)  # 'use strict mode' -> "strict", 'use exact decimals' -> "exact", 'use wrapping maths' -> "wrapping"

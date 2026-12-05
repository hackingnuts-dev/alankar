"""Internal instructions: the agreed shape handed from the Translator to the back end.

Each instruction is one small step. The back end only ever sees these, never
sentences, so a different back end (such as Arduino C++) can be added by
reading this same list.

Maths is broken into steps that each work out one answer into a numbered
temporary value, e.g. 'show (a plus b) times 2' becomes

    Calculate(#1 = a plus b)
    Calculate(#2 = #1 times 2)
    ShowValue(#2)

The Translator settles every kind first: both sides of a Calculate already
have the kind the answer needs (a whole number used with a decimal is
converted with ToDecimal), so the back end never has to decide anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..kinds import AnyKind, Kind, ListKind, RecordKind


@dataclass(frozen=True)
class Constant:
    """A value known while compiling, e.g. the text "Hello, world"."""
    kind: AnyKind
    value: str | int | float


@dataclass(frozen=True)
class NamedValue:
    """The current value of a name, e.g. total."""
    name: str
    kind: AnyKind


@dataclass(frozen=True)
class Temporary:
    """An answer worked out by an earlier step, e.g. #1."""
    number: int
    kind: AnyKind


@dataclass(frozen=True)
class Place:
    """Where a name's value is kept, given to a taught sentence that gives its input a new value: the sentence
    keeps its input there, so the new value is the name's (a sentence works on the real thing it is given)."""
    name: str
    kind: AnyKind


Operand = Constant | NamedValue | Temporary | Place


@dataclass(frozen=True)
class StoreName:
    """Remember a value under a name. The operand has the name's kind."""
    name: str
    operand: Operand


@dataclass(frozen=True)
class ShowValue:
    """Write one value to the screen, followed by a new line (unless new_line is no: then it is text)."""
    operand: Operand
    new_line: bool = True


@dataclass(frozen=True)
class Calculate:
    """target = left <op> right, where op is plus, minus, times, divide, remainder or join.
    For maths, left, right and target have the same kind; for join, all are text."""
    target: Temporary
    op: str
    left: Operand
    right: Operand
    stop_message: str = ""  # divide and remainder: what to say if right is zero; power: if it is negative
    too_big_message: str = ""  # power of whole numbers: what to say if the answer is too big


@dataclass(frozen=True)
class Negate:
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class ToDecimal:
    """A whole number as a decimal number: 5 -> 5.0"""
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class WholeOf:
    """The whole part of a decimal (towards zero), which must fit in a whole number: stops with the message (a printf
    form for the decimal) if it doesn't, or if it is not a number at all."""
    target: Temporary
    operand: Operand
    stop_message: str


@dataclass
class ToWhole:
    """A decimal number that must be whole, as a whole number: 3.0 -> 3. Stops with the message if it isn't."""
    target: Temporary
    operand: Operand
    stop_message: str


@dataclass(frozen=True)
class ToJson:
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class FunctionAddress:
    """Where a function is (for the bridge to call it: the steps for an address of a website)."""
    target: Temporary
    name: str


@dataclass(frozen=True)
class Keep:
    """A copy of a value, text and all, in the memory the program keeps (not a request's own memory)."""
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class ToText:
    """A number as text, written the same way 'show' writes it: 2.5 -> "2.5" """
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class AskFor:
    """Show the prompt, then read what the person types. target.kind is TEXT or DECIMAL;
    for DECIMAL, the program asks again until a number is typed."""
    target: Temporary
    prompt: Operand


@dataclass(frozen=True)
class Compare:
    """target (yes or no) = left <op> right; op is is, is not, more, less, at least or at most.
    left and right have the same kind."""
    target: Temporary
    op: str
    left: Operand
    right: Operand


@dataclass(frozen=True)
class Contains:
    """target (yes or no) = item is among container's items (a list), or inside it (text in text)."""
    target: Temporary
    container: Operand
    item: Operand


@dataclass(frozen=True)
class MathsFunction:
    """target = a maths function of the operand (decimal, or whole for abs of a whole number).
    sqrt and logarithms stop with stop_message (a printf form given the operand) outside where they work."""
    target: Temporary
    name: str
    operand: Operand
    stop_message: str = ""


@dataclass(frozen=True)
class Not:
    target: Temporary
    operand: Operand


# --- Lists ---------------------------------------------------------------------
# A list lives in memory owned by the program; a name holds where it is.
# Giving one name another's list makes a copy (CopyList), so names never share.

@dataclass(frozen=True)
class MakeList:
    target: Temporary
    items: tuple[Operand, ...]  # each already of the list's item kind


@dataclass(frozen=True)
class ListAdd:
    """Put item on the end of the list (changes the list in place). A set (unique) skips an item it has."""
    items: Operand
    item: Operand


@dataclass(frozen=True)
class Remove:
    """Take the first matching item out of a list or set, or a key (and its value) out of a table."""
    container: Operand
    item: Operand


@dataclass(frozen=True)
class ListLength:
    target: Temporary
    items: Operand


@dataclass(frozen=True)
class TextLength:
    """How many letters (not bytes) a text has."""
    target: Temporary
    text: Operand


@dataclass(frozen=True)
class ListItem:
    """target = the item at a position counting from 1. If there is no such item, stop with the message
    (a printf form given the position and the length), unless the message is empty."""
    target: Temporary
    items: Operand
    position: Operand
    stop_message: str


@dataclass(frozen=True)
class ListSlice:
    """target = a new list of the items from first to last (counting from 1); outside the list: stop."""
    target: Temporary
    items: Operand
    first: Operand
    last: Operand
    stop_message: str


@dataclass(frozen=True)
class SortList:
    """target = a sorted copy of the list; by a record field (index) if field is given."""
    target: Temporary
    items: Operand
    field: int | None
    largest_first: bool


@dataclass(frozen=True)
class TakeItem:
    """target = the first, last, smallest or largest item (by a record field if given), which is also taken out
    of the list. An empty list stops the program with the message."""
    target: Temporary
    items: Operand
    which: str
    field: int | None
    stop_message: str


@dataclass(frozen=True)
class ListAddFirst:
    """Put item at the start of the list (changes the list in place)."""
    items: Operand
    item: Operand


@dataclass(frozen=True)
class Position:
    target: Temporary
    items: Operand
    item: Operand


@dataclass(frozen=True)
class CopyList:
    target: Temporary
    items: Operand


@dataclass(frozen=True)
class ListToDecimal:
    """A new list with every whole number turned into a decimal number."""
    target: Temporary
    items: Operand


# --- Tables ------------------------------------------------------------------------
# A table is two lists side by side: its keys, and the value for each key.

@dataclass(frozen=True)
class MakeTable:
    target: Temporary
    entries: tuple[tuple[Operand, Operand], ...]


@dataclass(frozen=True)
class TableGet:
    """target = the table's value for the key; if it has none, fail with 'There is no ... in <name>.'"""
    target: Temporary
    table: Operand
    key: Operand
    name: str


@dataclass(frozen=True)
class TablePut:
    table: Operand
    key: Operand
    value: Operand


@dataclass(frozen=True)
class CountItems:
    """target = a table from each different item of the list to how many times it is there."""
    target: Temporary
    items: Operand


@dataclass(frozen=True)
class TableKeys:
    """target = a copy of the table's keys (or values) as a list."""
    target: Temporary
    table: Operand
    values: bool = False


# --- Records -------------------------------------------------------------------
# A record lives in memory like a list: one 8-byte slot per field, in its kind's field order.

@dataclass(frozen=True)
class MakeRecord:
    target: Temporary
    values: tuple[Operand, ...]  # in field order, each already of its field's kind


@dataclass(frozen=True)
class GetField:
    target: Temporary
    record: Operand
    index: int


@dataclass(frozen=True)
class SetField:
    record: Operand
    index: int
    value: Operand


@dataclass(frozen=True)
class PatternMatch:
    """target = does the whole text fit the pattern's table (yes or no), or (find_all) every part that does."""
    target: Temporary
    text: Operand
    dfa: object
    find_all: bool


@dataclass(frozen=True)
class ExitProgram:
    """End the program now, handing back this whole number."""
    code: Operand


@dataclass(frozen=True)
class Wrap:
    """target = the value, kept where it may be nothing (numbers are put in a box of their own)."""
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class Unwrap:
    """target = the value kept in something that may be nothing (which must not be nothing)."""
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class IsSomething:
    """target = yes if the value that may be nothing isn't."""
    target: Temporary
    operand: Operand


@dataclass(frozen=True)
class RecordTag:
    """target = which kind of its variant a record is (its tag: 0 for the first kind, 1 for the next, ...)."""
    target: Temporary
    record: Operand


@dataclass(frozen=True)
class CopyRecord:
    """A deep copy: records and lists inside are copied too."""
    target: Temporary
    record: Operand


# --- Taught sentences ----------------------------------------------------------

@dataclass(frozen=True)
class Call:
    """Use a taught sentence; target gets its answer (None if it gives nothing back)."""
    target: Temporary | None
    function: str
    arguments: tuple[Operand, ...]  # its value, its named values, then names it uses from the sentence around it


@dataclass(frozen=True)
class MachineCode:
    """x86-64 instructions (Intel syntax), with $0, $1, ... where each name's register goes; afterwards each
    name holds what was left in its register. clobbers: the registers the instructions name."""
    text: str
    names: tuple[str, ...]
    clobbers: tuple[str, ...]
    lines: tuple = ()  # for messages: each instruction's (line number, text as written), and the header line
    header: object = None


@dataclass(frozen=True)
class CallC:
    """target = a C function's answer (None: it gives nothing back, or the answer isn't needed)."""
    target: Temporary | None
    function: object  # a CFunction: its C types say how each value is passed
    arguments: tuple


@dataclass(frozen=True)
class CallBridge:
    """target = the answer of one of a bridge's functions (the AI pillar's: alankar/bridges/torch), given
    these values; None when it gives nothing back. It can fail, with a message."""
    target: Temporary | None
    symbol: str
    arguments: tuple


@dataclass(frozen=True)
class ExactWhere:
    """'use exact decimals': the line about to be worked on, for a message if an answer has too many digits."""
    said: str  # Line 4: 'show x times x'.


@dataclass(frozen=True)
class DebugLine:
    """In a program built for debugging, before each of its own lines: pause here if the debugger should
    (pause: the line says 'pause here'), and let the person look at the names this function has."""
    line: int
    text: str
    pause: bool


@dataclass(frozen=True)
class ChannelSend:
    """Put a value on a channel, waking anyone waiting for one."""
    channel: Operand
    value: Operand


@dataclass(frozen=True)
class ChannelTake:
    """target = the value sent to the channel first, taken off it; waits while it is empty. If nothing more can
    arrive (it is empty and no other thread is running), fail with the message. Without a channel: the value
    'channel_next' took last."""
    target: Temporary
    channel: Operand | None
    message: str


@dataclass(frozen=True)
class StartWork:
    """target = a new thread doing these steps. They use the names of the function they are written in
    (each name is the same memory in both), and anything that fails in them stops the program.
    own: names the thread has its own copies of; given: some of those, with their first values."""
    target: Temporary
    steps: tuple
    own: tuple = ()
    given: tuple = ()


@dataclass(frozen=True)
class ListData:
    """target = where a list's items are kept (for DataGet and DataPut; valid while its length doesn't change)."""
    target: Temporary
    items: Operand


@dataclass(frozen=True)
class DataGet:
    """target = the item at a position (counting from 1), read straight from where the items are kept: the
    position is known to be there."""
    target: Temporary
    data: Operand
    position: Operand


@dataclass(frozen=True)
class DataPut:
    """Change the item at a position (counting from 1), straight where the items are kept (known to be there)."""
    data: Operand
    position: Operand
    value: Operand


@dataclass(frozen=True)
class ListPut:
    """Change the item at a position (counting from 1) of a list. If there is no such item, stop with the message
    (a printf form given the position and the length), unless the message is empty."""
    items: Operand
    position: Operand
    value: Operand
    stop_message: str = ""


@dataclass(frozen=True)
class FinishWork:
    """Wait until the thread has done its steps."""
    thread: Operand


@dataclass(frozen=True)
class StartGenerator:
    """target = a pipe to a new generator: a taught sentence that uses 'give each', started in a thread of its
    own with these arguments. It waits until its first answer is asked for (with the text tool 'pipe_next')."""
    target: Temporary
    function: str
    arguments: tuple[Operand, ...]


@dataclass(frozen=True)
class GiveEach:
    """Inside a generator: hand this answer over through the pipe, and wait until the next one is asked for."""
    pipe: Operand
    value: Operand


@dataclass(frozen=True)
class PipeValue:
    """target = the answer a generator handed over last (after 'pipe_next' said there is one)."""
    target: Temporary
    pipe: Operand


@dataclass(frozen=True)
class GiveBack:
    """Leave the taught sentence, handing back the value."""
    value: Operand


# --- Text ----------------------------------------------------------------------

@dataclass(frozen=True)
class TextTool:
    """target = one of the runtime's text helpers applied to the operands, e.g. ('upper', text)."""
    target: Temporary
    tool: str
    operands: tuple[Operand, ...]


# --- Failures ------------------------------------------------------------------
# A failure (fail with, a file that can't be read, ...) sets a flag and a message.
# After anything that can fail, the program checks the flag: inside 'try to', it
# goes to the 'if that fails' steps; inside a taught sentence, it leaves it, so
# whoever used the sentence checks in turn; otherwise the program stops.

@dataclass(frozen=True)
class Fail:
    message: Operand  # text


@dataclass(frozen=True)
class IfFailed:
    """Go to the label if something has failed (otherwise carry on)."""
    label: int


@dataclass(frozen=True)
class ClearFailure:
    pass


@dataclass(frozen=True)
class StopIfFailed:
    """If something has failed, stop the program: show where, then the failure's message."""
    where: str


@dataclass(frozen=True)
class Stop:
    """Stop the program with a message (with value: a printf form, filled in with that whole number as %.0f)."""
    message: str
    value: "Operand | None" = None


@dataclass(frozen=True)
class TestResult:
    """Count one test, and show 'passed: <description>' or 'FAILED: <description> (<detail>)'.
    reason_failed: the test's value itself failed (the failure's message is shown, then cleared)."""
    passed: bool
    description: str
    detail: Operand | None = None
    reason_failed: bool = False


@dataclass(frozen=True)
class TestSummary:
    """At the end of 'alankar test': how many passed and failed; the program's exit code is 1 if any failed."""


@dataclass(frozen=True)
class LeaveFailed:
    """Leave this taught sentence because something failed (its answer is unused)."""


# --- Control flow -------------------------------------------------------------
# Decisions and loops become numbered labels and jumps between them. A
# temporary is only used between two labels; anything that must survive a
# jump is stored under a name.

@dataclass(frozen=True)
class Label:
    """A place the program can jump to."""
    number: int


@dataclass(frozen=True)
class Jump:
    label: int


@dataclass(frozen=True)
class Branch:
    """Go to if_yes when the condition is yes, otherwise to if_no."""
    condition: Operand
    if_yes: int
    if_no: int


Instruction = (StoreName | ShowValue | Calculate | Negate | ToDecimal | ToWhole | ToText | AskFor | Compare | Not
               | Label | Jump | Branch | MakeList | ListAdd | ListLength | TextLength | ListItem | CopyList
               | ListToDecimal | Call | GiveBack | MakeRecord | GetField | SetField | CopyRecord | Fail | IfFailed
               | ClearFailure | StopIfFailed | LeaveFailed | Stop | TextTool | Contains | MakeTable | TableGet
               | TablePut | TableKeys | Remove | ListSlice | SortList | Position | CountItems | MathsFunction | ToJson | TestResult | TestSummary)


@dataclass
class Function:
    """A taught sentence (one instance of it): its own instructions, run when it is used."""
    name: str
    params: list[tuple[str, AnyKind]]  # the name each input goes by inside it, and its kind
    result_kind: AnyKind | None
    instructions: list[Instruction]
    no_answer_message: str  # if it reaches its end without 'give back' but must give an answer
    generator: bool = False  # it uses 'give each': it runs in a thread of its own, its last input is its pipe
    places: frozenset = frozenset()  # inputs it is given as a Place (where the name's value is kept)
    handler: bool = False  # the steps for an address of a website: it uses the program's own names


@dataclass
class InstructionList:
    instructions: list[Instruction]
    functions: list[Function] = field(default_factory=list)
    testing: bool = False  # built by 'alankar test': tests run, and the exit code says if any failed
    recording: bool = False  # it keeps a record of what happens: messages it stops with are recorded too
    exact: bool = False      # 'use exact decimals': every decimal is an exact decimal
    strict: bool = False     # 'use strict mode': decimals are never fused, and asked numbers never change
    windowed: bool = False   # it makes a window: built as a Windows app (no console), with modern-looking controls
    debugging: bool = False  # built for the debugger: each line may pause
    target: str = "windows"  # the kind of computer it is built for: windows, web or arduino
    shared: bool = False     # the program's names are kept where every function can reach them (a website's)
    serves: bool = False     # it serves a website: a mistake while answering a request answers it, and goes on

    def __str__(self) -> str:
        return "\n".join(str(i) for i in self.instructions)

    def constants(self) -> list[Constant]:
        """Every constant any instruction uses."""
        found = []
        for instruction in self.instructions + [i for f in self.functions for i in f.instructions]:
            for value in vars(instruction).values():
                for one in value if isinstance(value, tuple) else (value,):
                    if isinstance(one, Constant):
                        found.append(one)
        return found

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

from dataclasses import dataclass

from ..kinds import Kind


@dataclass(frozen=True)
class Constant:
    """A value known while compiling, e.g. the text "Hello, world"."""
    kind: Kind
    value: str | int | float


@dataclass(frozen=True)
class NamedValue:
    """The current value of a name, e.g. total."""
    name: str
    kind: Kind


@dataclass(frozen=True)
class Temporary:
    """An answer worked out by an earlier step, e.g. #1."""
    number: int
    kind: Kind


Operand = Constant | NamedValue | Temporary


@dataclass(frozen=True)
class StoreName:
    """Remember a value under a name. The operand has the name's kind."""
    name: str
    operand: Operand


@dataclass(frozen=True)
class ShowValue:
    """Write one value to the screen, followed by a new line."""
    operand: Operand


@dataclass(frozen=True)
class Calculate:
    """target = left <op> right, where op is plus, minus, times, divide, remainder or join.
    For maths, left, right and target have the same kind; for join, all are text."""
    target: Temporary
    op: str
    left: Operand
    right: Operand
    stop_message: str = ""  # divide and remainder: what to say if right is zero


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
class ToWhole:
    """A decimal number that must be whole, as a whole number: 3.0 -> 3. Stops with the message if it isn't."""
    target: Temporary
    operand: Operand
    stop_message: str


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
class Not:
    target: Temporary
    operand: Operand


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
               | Label | Jump | Branch)


@dataclass
class InstructionList:
    instructions: list[Instruction]

    def __str__(self) -> str:
        return "\n".join(str(i) for i in self.instructions)

    def constants(self) -> list[Constant]:
        """Every constant any instruction uses."""
        found = []
        for instruction in self.instructions:
            for value in vars(instruction).values():
                if isinstance(value, Constant):
                    found.append(value)
        return found

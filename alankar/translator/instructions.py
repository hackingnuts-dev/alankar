"""Internal instructions: the agreed shape handed from the Translator to the back end.

Each instruction is one small step. The back end only ever sees these, never
sentences, so a different back end (such as Arduino C++) can be added by
reading this same list.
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


Operand = Constant | NamedValue


@dataclass(frozen=True)
class StoreName:
    """Remember a value under a name."""
    name: str
    operand: Operand


@dataclass(frozen=True)
class ShowValue:
    """Write one value to the screen, followed by a new line."""
    operand: Operand


Instruction = StoreName | ShowValue


@dataclass
class InstructionList:
    instructions: list[Instruction]

    def __str__(self) -> str:
        return "\n".join(str(i) for i in self.instructions)

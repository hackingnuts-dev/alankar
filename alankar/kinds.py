"""The kinds of value a name or expression can hold.

The Checker gives every value a kind while compiling. The running program
never checks kinds, which is part of how Alankar stays fast.
"""

from dataclasses import dataclass
from enum import Enum


class Kind(Enum):
    TEXT = "text"
    WHOLE = "whole number"
    DECIMAL = "decimal number"
    YES_NO = "yes or no"
    NOTHING = "nothing"  # only the word 'nothing' itself; a name that may be nothing keeps its own kind

    def __str__(self) -> str:
        return self.value


_PLURAL = {Kind.TEXT: "text", Kind.WHOLE: "whole numbers", Kind.DECIMAL: "decimal numbers",
           Kind.YES_NO: "yes-or-no values"}


@dataclass(frozen=True)
class ListKind:
    """A list, all of whose items have one kind: a list of whole numbers."""
    item: Kind

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"list of {_PLURAL.get(self.item, str(self.item))}"


AnyKind = Kind | ListKind

WHOLE_MIN = -(2**63)
WHOLE_MAX = 2**63 - 1

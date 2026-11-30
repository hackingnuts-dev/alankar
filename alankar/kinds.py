"""The kinds of value a name or expression can hold.

The Checker gives every value a kind while compiling. The running program
never checks kinds, which is part of how Alankar stays fast.
"""

from enum import Enum


class Kind(Enum):
    TEXT = "text"
    WHOLE = "whole number"
    DECIMAL = "decimal number"
    YES_NO = "yes or no"
    NOTHING = "nothing"  # only the word 'nothing' itself; a name that may be nothing keeps its own kind

    def __str__(self) -> str:
        return self.value


WHOLE_MIN = -(2**63)
WHOLE_MAX = 2**63 - 1

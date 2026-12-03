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
    DATE = "date"  # a calendar day: 15 March 2024 (kept as days since 1 January 1970)
    COMPLEX = "complex number"  # 3 plus 4i: a real part and an imaginary part
    HUGE = "huge whole number"  # a whole number with any number of digits: 2 to the power of 100

    def __str__(self) -> str:
        return self.value


_PLURAL = {Kind.TEXT: "text", Kind.WHOLE: "whole numbers", Kind.DECIMAL: "decimal numbers",
           Kind.YES_NO: "yes-or-no values", Kind.DATE: "dates", Kind.COMPLEX: "complex numbers",
           Kind.HUGE: "huge whole numbers"}


@dataclass(frozen=True)
class ListKind:
    """A list, all of whose items have one kind: a list of whole numbers. A set is a list that never holds
    the same item twice (unique)."""
    item: Kind
    unique: bool = False

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        what = "set" if self.unique else "list"
        if isinstance(self.item, ListKind):
            return f"{what} of lists"
        if type(self.item).__name__ in ("TableKind", "MatrixKind", "ChannelKind"):  # (not 'whole numberss')
            return f"{what} of {type(self.item).__name__[:-4].lower().replace('matrix', 'matrice')}s"
        name = str(self.item)
        plural = name + ("es" if name.endswith(("s", "x", "sh", "ch")) else "s")  # list of persons, of passes
        return f"{what} of {_PLURAL.get(self.item, plural)}"


@dataclass(frozen=True)
class MatrixKind(ListKind):
    """A grid of numbers: a list of rows that all have the same length ('a matrix of (1, 2), (3, 4)').
    item is the kind of a row: a list of whole or decimal numbers."""

    @property
    def number(self) -> "Kind":
        return self.item.item

    def __str__(self) -> str:
        return f"matrix of {_PLURAL.get(self.item.item, str(self.item.item))}"


@dataclass(frozen=True)
class RecordKind:
    """A record: a person with name (text) and age (a whole number). Every person has the same fields."""
    type_name: str
    fields: tuple[tuple[str, "AnyKind"], ...]
    tag: int | None = None       # for one kind of a variant (a circle, of shape): which one it is
    variant: str | None = None   # and the variant it belongs to

    @property
    def value(self) -> str:
        return str(self)

    def field(self, name: str) -> tuple[int, "AnyKind"] | None:
        for index, (field_name, kind) in enumerate(self.fields):
            if field_name == name:
                return index, kind
        return None

    def __str__(self) -> str:
        return self.type_name


@dataclass(frozen=True)
class ChoiceKind:
    """One of a fixed set of choices: 'light is one of red, amber, green' makes the kind 'light'."""
    name: str
    options: tuple[str, ...]

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class TableKind:
    """A table: looks a value up by a key. 'a table of "pen" to 15' is a table from text to whole numbers."""
    key: "AnyKind"
    value: "AnyKind"

    @property
    def item(self):  # going through a table ('for each') goes through its keys
        return self.key

    @property
    def keys(self) -> "ListKind":
        return ListKind(self.key)

    @property
    def values(self) -> "ListKind":
        return ListKind(self.value)

    def __str__(self) -> str:
        if self.key is Kind.NOTHING:
            return "table"
        return f"table from {_PLURAL.get(self.key, str(self.key) + 's')} to {_PLURAL.get(self.value, str(self.value) + 's')}"


@dataclass(frozen=True)
class VariantKind:
    """One of several kinds of record: 'a shape is a circle with radius, or a square with side'."""
    name: str
    options: tuple[RecordKind, ...]

    @property
    def value(self) -> str:
        return str(self)

    def option(self, name: str) -> RecordKind | None:
        return next((o for o in self.options if o.type_name == name), None)

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class MaybeKind:
    """A record field that can be nothing ('a person with name "Ravi" and home nothing'), and anything read
    through one ('student's home's city')."""
    inner: "AnyKind"

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"{self.inner} or nothing"


@dataclass(frozen=True)
class SentenceKind:
    """A taught sentence used as a value: 'apply double to each number in numbers', 'action is double'.
    Each sentence is its own kind, so it is always known which one is meant."""
    name: str

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"sentence '{self.name}'"


@dataclass(frozen=True)
class ChannelKind:
    """A channel: a queue that threads send values to and take them from, all of one kind
    ('results is a channel', then 'send 5 to results'). Unlike a list, a channel is shared, never copied."""
    item: "AnyKind"

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"channel of {_PLURAL.get(self.item, str(self.item) + 's')}"


@dataclass(frozen=True)
class OutsideKind:
    """A value made and kept by something outside Alankar, which the program holds and passes back to it but
    can't look inside: a Python value (from the Python bridge), a network or a data set (the AI pillar).
    It is held as a pointer; 'show' writes what its owner says it is. `a` is how it is named in a sentence."""
    name: str
    a: str

    @property
    def value(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return self.name


AnyKind = (Kind | ChannelKind | ListKind | RecordKind | ChoiceKind | TableKind | SentenceKind | VariantKind
           | MaybeKind | OutsideKind)

WHOLE_MIN = -(2**63)
WHOLE_MAX = 2**63 - 1

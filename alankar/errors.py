"""Errors, written for people.

Every mistake in a user's program is reported with four parts:
where it happened (line number and the sentence itself), what went wrong,
why, and how to fix it. For example:

    Line 3: 'show totl'. I don't know the name 'totl'. Did you mean 'total'?

For editors, an error can also say exactly which characters are wrong
(`span`) and offer ready-made `fixes` that replace those characters.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class _Located(Protocol):
    number: int
    text: str


@dataclass(frozen=True)
class Fix:
    """A suggested correction: replace the error's span with `replacement`."""
    title: str
    replacement: str


class AlankarError(Exception):
    """A mistake in the user's Alankar program."""

    def __init__(
        self,
        what: str,
        *,
        at: _Located | None = None,
        why: str = "",
        fix: str = "",
        span: tuple[int, int] | None = None,
        fixes: list[Fix] | None = None,
        warning: bool = False,
    ):
        self.what = what
        self.why = why or ""  # (never None, whoever makes it)
        self.fix = fix or ""
        self.line = at.number if at else None
        self.sentence = at.text if at else None
        self.file = getattr(at, "file", "") or ""  # a mistake in a file the program uses
        # Columns in the line as written: start inclusive, end exclusive, counted from 0.
        # None means "the whole sentence".
        self.span = span
        self.fixes = fixes or []
        self.warning = warning  # a likely mistake that doesn't stop the program being built
        self.note = False  # (with warning) not a mistake at all, just worth knowing: 'runs at Python speed'
        super().__init__(str(self))

    def explanation(self) -> str:
        """What, why and how to fix, without the location (an editor shows that itself)."""
        return " ".join(p for p in (self.what, self.why, self.fix) if p)

    def __str__(self) -> str:
        line = f"{self.file}, line {self.line}" if self.file else f"Line {self.line}"
        where = f"{line}: '{self.sentence}'. " if self.line is not None else ""
        return where + self.explanation()


class BuildError(Exception):
    """A problem with the tools on this computer, not with the user's program."""

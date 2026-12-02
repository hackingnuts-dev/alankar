"""Values kept by something outside Alankar (kinds.OutsideKind): who writes each one as text, and which
pieces a program that uses them needs built in."""

from __future__ import annotations

# The C function that writes a value of each outside kind as text: char *f(void *value, Alloc alloc)
_TEXT = {"Python value": "alk_py_text"}


def text_function(kind) -> str:
    return _TEXT[kind.name]


def register_text(kind_name: str, function: str) -> None:
    _TEXT[kind_name] = function

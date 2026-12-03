"""Reading the system and device pillar's values (alankar/bridges/system/pillar.py): 'the computer's processor',
'the computer's memory', 'the computer's drives', 'the computer's battery', 'the computer's network', 'the running
programs'."""

from __future__ import annotations

from .lexer import TokenKind
from .tree import SystemValue


def _possessive(parser, offset: int) -> bool:
    at = parser.i + offset
    return at < len(parser.tokens) and parser.tokens[at].kind is TokenKind.POSSESSIVE


def system_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    from ..bridges.system.pillar import READINGS
    if not parser.at("the"):
        return None
    if parser.at("the", "computer") and _possessive(parser, 2) and parser.word(3) in READINGS:
        parser.i += 4
        return SystemValue(parser.line, READINGS[parser.tokens[parser.i - 1].value], span=parser.span(start))
    if parser.at("the", "running", "programs"):
        parser.i += 3
        return SystemValue(parser.line, "programs", span=parser.span(start))
    return None

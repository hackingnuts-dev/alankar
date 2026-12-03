"""Reading the system and device pillar's values (alankar/bridges/system/pillar.py): 'the computer's processor',
'the computer's memory', 'the computer's drives', 'the computer's battery', 'the computer's network', 'the running
programs', 'the graphics card'."""

from __future__ import annotations

from .lexer import TokenKind
from .tree import SystemValue


def _possessive(parser, offset: int) -> bool:
    at = parser.i + offset
    return at < len(parser.tokens) and parser.tokens[at].kind is TokenKind.POSSESSIVE


def system_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    from ..bridges.system.pillar import OWN_READINGS, READINGS
    if not parser.at("the"):
        return None
    mine = parser.at("the", "computer") and _possessive(parser, 2)  # the computer's memory
    after, readings = (3, READINGS) if mine else (1, OWN_READINGS)  # the running programs
    for words, op in readings.items():
        if all(parser.word(after + k) == word for k, word in enumerate(words)):
            parser.i += after + len(words)
            return SystemValue(parser.line, op, span=parser.span(start))
    return None

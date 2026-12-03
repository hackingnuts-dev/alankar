"""Reading the system and device pillar's values and sentences (alankar/bridges/system/pillar.py): 'the computer's
processor', 'the computer's memory', 'the computer's drives', 'the computer's battery', 'the computer's network',
'the running programs', 'the graphics card', 'the computer's temperatures', 'the computer's fans', 'the computer's
power plan', 'the priority of this program'; and the sentences that change the computer: 'allow hardware changes',
'set the power plan to ...', 'set the power mode to ...', 'set the priority of ... to ...', 'undo the hardware
changes'."""

from __future__ import annotations

from ..errors import AlankarError
from .lexer import SourceLine, TokenKind
from .tree import AllowHardware, NumberLiteral, SystemStep, SystemValue, TextLiteral


def _possessive(parser, offset: int) -> bool:
    at = parser.i + offset
    return at < len(parser.tokens) and parser.tokens[at].kind is TokenKind.POSSESSIVE


def system_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    from ..bridges.system.pillar import READINGS
    if not parser.at("the"):
        return None
    line = parser.line
    if parser.at("the", "computer") and _possessive(parser, 2):
        for words, op in READINGS.items():
            if all(parser.word(3 + k) == word for k, word in enumerate(words)):
                parser.i += 3 + len(words)
                return SystemValue(line, op, span=parser.span(start))
        return None
    from ..bridges.system.pillar import OWN_READINGS
    for words, op in OWN_READINGS.items():
        if all(parser.word(1 + k) == word for k, word in enumerate(words)):
            parser.i += 1 + len(words)
            return SystemValue(line, op, span=parser.span(start))
    if parser.at("the", "priority", "of", "this", "program"):
        parser.i += 5
        return SystemValue(line, "priority", [NumberLiteral(line, 0, span=parser.span(start))],
                           span=parser.span(start))
    if parser.at("the", "priority", "of"):
        parser.i += 3
        return SystemValue(line, "priority", [parser.unary()], span=parser.span(start))
    return None


# --- the sentences that change the computer -----------------------------------------------------------------------

MODES = ("best power efficiency", "balanced", "best performance")
PRIORITIES = ("low", "below normal", "normal", "above normal", "high")


def _words(captured, line: SourceLine, slot: str, allowed: tuple, what: str):
    tokens = captured[slot]
    said = " ".join(t.value for t in tokens)
    if said == "realtime" or said == "real time":
        raise AlankarError("Alankar doesn't give a program realtime priority.", at=line,
                           why="A program with realtime priority that is busy can keep the mouse, the keyboard and "
                               "the disk waiting, so the whole computer stops answering.",
                           fix="Use high.", span=(tokens[0].span[0], tokens[-1].span[1]))
    if said not in allowed:
        raise AlankarError(f"There is no {what} called '{said}'.", at=line,
                           why=f"The {what}s are {', '.join(allowed[:-1])} and {allowed[-1]}.",
                           fix=f"Use one of them, for example '{allowed[-1]}'.",
                           span=(tokens[0].span[0], tokens[-1].span[1]))
    return TextLiteral(line, said, span=(tokens[0].span[0], tokens[-1].span[1]))


def build_allow(line: SourceLine, captured, patterns) -> AllowHardware:
    return AllowHardware(line)


def build_change(line: SourceLine, captured, patterns) -> SystemStep:
    from .values import read_value
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    if words[0] == "undo":
        return SystemStep(line, "undo changes")
    what = words[2]
    if what == "power" and words[3] == "plan":
        return SystemStep(line, "set power plan", [read_value(captured["value"], line)])
    if what == "power":
        return SystemStep(line, "set power mode", [_words(captured, line, "words", MODES, "power mode")])
    level = _words(captured, line, "words", PRIORITIES, "priority")
    if "value" in captured:
        return SystemStep(line, "set priority", [read_value(captured["value"], line), level])
    return SystemStep(line, "set priority", [NumberLiteral(line, 0, span=line.tokens[0].span), level])


BUILDERS = {"allow": build_allow, "hardware": build_change}

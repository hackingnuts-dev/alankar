"""Reading the signals pillar's values and sentences (alankar/bridges/signals/pillar.py).

Values:
    a recording of S seconds from the microphone       a sound from F
    a raw recording of S seconds from the microphone
    a tone of H hertz for S seconds                     a sweep from H to H hertz for S seconds
    a noise for S seconds                               a silence for S seconds
        (a tone, a sweep and a noise may end 'at D decibels')
    the part of X from A to B seconds
    the strongest frequency of X                        the frequencies of X            the events in X
    the birds in X, the sounds in X                     (and 'with at least N percent confidence')

Sounds are joined, mixed and made louder or quieter with 'joined with', 'plus' and 'times' (the checker makes them
the pillar's when a side is a sound).

Sentences (patterns/core.patterns: 'listening'):
    stop listening
"""

from __future__ import annotations

from .lexer import SourceLine
from .tree import NumberLiteral, SignalStep, SignalValue

_SECONDS = ("seconds", "second")


def _number(parser):
    """One number (or name, or bracketed sum): before 'hertz', 'seconds', 'to', ... ."""
    return parser.power()


def _seconds(parser):
    value = _number(parser)
    if parser.word() not in _SECONDS:
        parser.expect("seconds")
    parser.i += 1
    return value


def _loudness(parser, line, start):
    """'at -20 decibels' (or the usual loudness)."""
    if parser.at("at") and parser.i + 2 < len(parser.tokens):
        saved = parser.i
        parser.i += 1
        try:
            value = parser.sum()
        except Exception:
            parser.i = saved
            return _usual(line, parser, start)
        if parser.word() in ("decibels", "decibel", "db"):
            parser.i += 1
            return value
        parser.i = saved
    return _usual(line, parser, start)


def _usual(line, parser, start):
    from ..bridges.signals.pillar import USUAL_LOUDNESS
    return NumberLiteral(line, USUAL_LOUDNESS, span=parser.span(start), written=str(USUAL_LOUDNESS))


def _confidence(parser, line, start):
    """'with at least 80 percent confidence' (or the usual)."""
    from ..bridges.signals.pillar import USUAL_CONFIDENCE
    if parser.at("with", "at", "least"):
        parser.i += 3
        value = _number(parser)
        parser.expect("percent")
        parser.expect("confidence")
        return value
    return NumberLiteral(line, USUAL_CONFIDENCE, span=parser.span(start), written=str(USUAL_CONFIDENCE))


def signal_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    word = parser.word()
    if word == "a":
        if parser.at("a", "recording", "of") or parser.at("a", "raw", "recording", "of"):
            saved = parser.i
            raw = parser.at("a", "raw")
            parser.i += 4 if raw else 3
            seconds = _seconds(parser)
            if not parser.at("from", "the", "microphone"):
                parser.i = saved
                return None
            parser.i += 3
            how = NumberLiteral(line, 1 if raw else 0, span=parser.span(start), written="1" if raw else "0")
            return SignalValue(line, "record", [seconds, how], span=parser.span(start))
        if parser.at("a", "sound", "from"):
            parser.i += 3
            return SignalValue(line, "load", [parser.file_name()], span=parser.span(start))
        if parser.at("a", "tone", "of"):
            parser.i += 3
            hertz = _number(parser)
            parser.expect("hertz")
            parser.expect("for")
            seconds = _seconds(parser)
            return SignalValue(line, "tone", [hertz, seconds, _loudness(parser, line, start)], span=parser.span(start))
        if parser.at("a", "sweep", "from"):
            parser.i += 3
            low = _number(parser)
            parser.expect("to")
            high = _number(parser)
            parser.expect("hertz")
            parser.expect("for")
            seconds = _seconds(parser)
            return SignalValue(line, "sweep", [low, high, seconds, _loudness(parser, line, start)],
                               span=parser.span(start))
        if parser.at("a", "noise", "for"):
            parser.i += 3
            seconds = _seconds(parser)
            return SignalValue(line, "noise", [seconds, _loudness(parser, line, start)], span=parser.span(start))
        if parser.at("a", "silence", "for"):
            parser.i += 3
            return SignalValue(line, "silence", [_seconds(parser)], span=parser.span(start))
        return None
    if word == "the":
        if parser.at("the", "part", "of") and parser.i + 3 < len(parser.tokens):
            saved = parser.i
            parser.i += 3
            whole = _number(parser)
            if not parser.at("from"):
                parser.i = saved
                return None
            parser.i += 1
            first = _number(parser)
            parser.expect("to")
            last = _seconds(parser)
            return SignalValue(line, "part", [whole, first, last], span=parser.span(start))
        if parser.at("the", "strongest", "frequency", "of"):
            parser.i += 4
            return SignalValue(line, "strongest", [_number(parser)], span=parser.span(start))
        if parser.at("the", "frequencies", "of"):
            parser.i += 3
            return SignalValue(line, "frequencies", [_number(parser)], span=parser.span(start))
        if parser.at("the", "birds", "in") or parser.at("the", "sounds", "in"):
            birds = parser.word(1) == "birds"
            parser.i += 3
            heard = _number(parser)
            least = _confidence(parser, line, start)
            which = NumberLiteral(line, int(birds), span=parser.span(start), written=str(int(birds)))
            return SignalValue(line, "identify", [heard, least, which], span=parser.span(start))
        if parser.at("the", "events", "in"):
            parser.i += 3
            return SignalValue(line, "events", [_number(parser)], span=parser.span(start))
        return None
    return None


# --- the sentences ------------------------------------------------------------------------------------------------

def build_listening(line: SourceLine, captured, patterns) -> SignalStep:
    """stop listening."""
    return SignalStep(line, "stop listening", [])


BUILDERS = {"listening": build_listening}

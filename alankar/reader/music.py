"""Reading the sound and music pillar's values (alankar/bridges/music/pillar.py).

    a note "A4" for 2 beats             a chord "C major" for 1 beat         (or 'for 0.5 seconds')
    a tune "C4 D4 E4:2"                 a rhythm "k.h.s.h."
        (each may end 'on the piano' and 'at 100 beats a minute', in either order)
    the pitch of clip                   the notes in clip                    the tempo of clip
    the note of 440 hertz               the frequency of the note "A4"

and, after a sound: 'clip faded in over 1 second', 'clip faded out over 2 seconds' (see values.py's postfix loop)."""

from __future__ import annotations

from ..errors import AlankarError
from .tree import MusicValue, NumberLiteral, TextLiteral

_BEATS = ("beats", "beat")
_SECONDS = ("seconds", "second")


def _length(parser):
    """'2 beats' or '0.5 seconds': the number, and 1 for beats or 0 for seconds."""
    value = parser.power()
    word = parser.word()
    if word in _BEATS or word in _SECONDS:
        parser.i += 1
        return value, word in _BEATS
    parser.expect("beats")


def _name(parser, kind: str):
    """The note's or chord's name, up to 'for' (outside brackets): read on its own, so '"A4" for 2' isn't read as a
    lookup in a table."""
    from .lexer import TokenKind
    from .values import read_value
    begin, depth = parser.i, 0
    while parser.i < len(parser.tokens):
        token = parser.tokens[parser.i]
        if token.kind is TokenKind.LEFT_BRACKET:
            depth += 1
        elif token.kind is TokenKind.RIGHT_BRACKET:
            depth -= 1
        elif depth == 0 and token.kind is TokenKind.WORD and token.value == "for":
            break
        parser.i += 1
    if parser.i == begin or parser.i == len(parser.tokens):
        example = '"A4" for 1 beat' if kind == "note" else '"C major" for 2 beats'
        raise AlankarError(f"A {kind} is written like: a {kind} {example}.", at=parser.line,
                           span=parser.span(begin - 2))
    return read_value(parser.tokens[begin:parser.i], parser.line)


def _options(parser, line, start, drums: bool):
    """'on the piano' and 'at 100 beats a minute', in either order: (instrument, tempo), the usual where not said."""
    from ..bridges.music.pillar import DRUMS, INSTRUMENTS, USUAL_TEMPO
    instrument = tempo = None
    while True:
        if instrument is None and parser.at("on", "the") and parser.i + 2 < len(parser.tokens):
            token = parser.tokens[parser.i + 2]
            names = DRUMS if drums else INSTRUMENTS
            if token.value not in names:
                raise AlankarError(f"'{token.value}' isn't {'a drum' if drums else 'an instrument'} here.", at=line,
                                   fix=("The drums are " if drums else "The instruments are ")
                                   + ", ".join(f"'on the {n}'" for n in names if n not in ("kick", "hat")) + ".",
                                   span=token.span)
            instrument = TextLiteral(line, token.value, span=token.span)
            parser.i += 3
        elif tempo is None and parser.at("at") and parser.i + 1 < len(parser.tokens):
            saved = parser.i
            parser.i += 1
            value = parser.power()
            if not (parser.at("beats", "a", "minute") or parser.at("beats", "per", "minute")):
                parser.i = saved
                break
            parser.i += 3
            tempo = value
        else:
            break
    span = parser.span(start)
    if instrument is None:
        usual = "drum" if drums else "piano"
        instrument = TextLiteral(line, usual, span=span)
    if tempo is None:
        tempo = NumberLiteral(line, USUAL_TEMPO, span=span, written=str(USUAL_TEMPO))
    return instrument, tempo


def music_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    word = parser.word()
    if word == "a" and parser.i + 1 < len(parser.tokens):
        kind = parser.word(1)
        if kind in ("note", "chord") and parser.i + 2 < len(parser.tokens) and parser.word(2) != "of":
            parser.i += 2
            name = _name(parser, kind)
            parser.expect("for")
            length, in_beats = _length(parser)
            beats = NumberLiteral(line, int(in_beats), span=length.span, written=str(int(in_beats)))
            instrument, tempo = _options(parser, line, start, drums=False)
            return MusicValue(line, kind, [name, length, beats, tempo, instrument], span=parser.span(start))
        if kind in ("tune", "rhythm") and parser.i + 2 < len(parser.tokens) and parser.word(2) != "of":
            parser.i += 2
            written = parser.power()
            instrument, tempo = _options(parser, line, start, drums=kind == "rhythm")
            return MusicValue(line, kind, [written, tempo, instrument], span=parser.span(start))
        return None
    if word == "the":
        if parser.at("the", "pitch", "of"):
            parser.i += 3
            return MusicValue(line, "pitch", [parser.power()], span=parser.span(start))
        if parser.at("the", "notes", "in"):
            parser.i += 3
            return MusicValue(line, "notes", [parser.power()], span=parser.span(start))
        if parser.at("the", "tempo", "of"):
            parser.i += 3
            return MusicValue(line, "tempo", [parser.power()], span=parser.span(start))
        if parser.at("the", "frequency", "of", "the", "note"):
            parser.i += 5
            return MusicValue(line, "frequency of", [parser.power()], span=parser.span(start))
        if parser.at("the", "note", "of"):
            saved = parser.i
            parser.i += 3
            from .tree import FieldRef
            hertz = parser.power()
            if parser.at("hertz"):
                parser.i += 1
            elif not (isinstance(hertz, FieldRef) and hertz.field == "hertz"):  # (the note of f's hertz)
                parser.i = saved
                return None
            return MusicValue(line, "note of", [hertz], span=parser.span(start))
    return None


def faded(parser, base, start):
    """After a sound: 'faded in over 1 second' or 'faded out over 2 seconds' (or None, the parser where it was)."""
    if not (parser.at("faded", "in", "over") or parser.at("faded", "out", "over")):
        return None
    line = parser.line
    out = parser.word(1) == "out"
    parser.i += 3
    seconds = parser.power()
    if parser.word() not in _SECONDS:
        parser.expect("seconds")
    parser.i += 1
    which = NumberLiteral(line, int(out), span=seconds.span, written=str(int(out)))
    return MusicValue(line, "fade", [base, seconds, which], span=parser.span(start))

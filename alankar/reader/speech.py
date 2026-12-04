"""Reading the speech and language pillar's values and sentences (alankar/bridges/speech/pillar.py).

Before a value:

    the words in X                  the English words in X, the Hindi words in X
    the language spoken in X        the speech of X (in Hindi, in English)
    the command in X out of Y       the voices on this computer       the name of the microphone

After one (values.py asks speech_after at SPEECH_WORDS):

    X translated into Hindi         X translated into English
    X translated into French by the AI      (any language the AI knows; Hindi and English too)
    X turned into Hindi text        X turned into English text       X turned into text (English or Hindi)
                                    (a sound: what was said, as 'the Hindi words in X' and 'the words in X')

Sentences (patterns/core.patterns: 'speaking'):
    read X aloud                    read X aloud in Hindi, read X aloud in English

'play clip' is the games pillar's words (the checker makes it this pillar's when clip is a sound)."""

from __future__ import annotations

from .lexer import SourceLine, TokenKind
from .tree import SpeechStep, SpeechValue, TextLiteral

SPEECH_WORDS = frozenset({"translated", "turned"})
NAMED = {"english": "English", "hindi": "Hindi"}


def _nothing(line, parser, start) -> TextLiteral:
    return TextLiteral(line, "", span=parser.span(start))


def _language_after(parser, line, start):
    """'in Hindi' or 'in English' after a value, or "" (and the parser where it was)."""
    if parser.word() == "in" and parser.word(1) in NAMED:
        parser.i += 2
        return TextLiteral(line, NAMED[parser.word(-1)], span=parser.span(parser.i - 1))
    return _nothing(line, parser, start)


def speech_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    if parser.word() != "the":
        return None
    if parser.at("the", "words", "in") or (parser.word(1) in NAMED and parser.at("the", parser.word(1), "words",
                                                                                   "in")):
        language = NAMED.get(parser.word(1), "")
        parser.i += 3 if not language else 4
        heard = parser.power()
        return SpeechValue(line, "words", [heard, TextLiteral(line, language, span=parser.span(start))],
                           span=parser.span(start))
    if parser.at("the", "language", "spoken", "in"):
        parser.i += 4
        return SpeechValue(line, "language", [parser.power()], span=parser.span(start))
    if parser.at("the", "speech", "of"):
        parser.i += 3
        text = parser.power()
        language = _language_after(parser, line, start)
        return SpeechValue(line, "speech", [text, language], span=parser.span(start))
    if parser.at("the", "command", "in"):
        saved = parser.i
        parser.i += 3
        heard = parser.power()
        if not parser.at("out", "of"):
            parser.i = saved
            return None
        parser.i += 2
        return SpeechValue(line, "command", [heard, parser.power()], span=parser.span(start))
    if parser.at("the", "name", "of", "the", "microphone"):
        parser.i += 5
        return SpeechValue(line, "microphone", [], span=parser.span(start))
    if parser.at("the", "voices", "on", "this", "computer"):
        parser.i += 5
        return SpeechValue(line, "voices", [], span=parser.span(start))
    return None


def speech_after(parser, start: int, value):
    """'translated into Hindi' (or 'into French by the AI'), or 'turned into Hindi text', after a value, or None (and
    the parser where it was)."""
    line = parser.line
    if parser.at("turned", "into", "text"):
        parser.i += 3
        return SpeechValue(line, "words", [value, TextLiteral(line, "", span=parser.span(start))],
                           span=parser.span(start))
    if parser.at("turned", "into") and parser.word(2) in NAMED and parser.word(3) == "text":
        language = NAMED[parser.word(2)]
        parser.i += 4
        return SpeechValue(line, "words", [value, TextLiteral(line, language, span=parser.span(start))],
                           span=parser.span(start))
    if not parser.at("translated", "into"):
        return None
    back = parser.i
    parser.i += 2
    token = parser.tokens[parser.i] if parser.i < len(parser.tokens) else None
    if token is None or token.kind not in (TokenKind.WORD, TokenKind.TEXT):
        parser.i = back
        return None
    language = token.value if token.kind is TokenKind.TEXT else token.text
    language = language[:1].upper() + language[1:]
    parser.i += 1
    words = TextLiteral(line, language, span=token.span)
    if parser.at("by", "the", "ai"):
        parser.i += 3
        return SpeechValue(line, "translate by ai", [value, words], span=parser.span(start))
    return SpeechValue(line, "translate", [value, words], span=parser.span(start))


# --- the sentences ------------------------------------------------------------------------------------------------

def build_speaking(line: SourceLine, captured, patterns) -> SpeechStep:
    """read X aloud, read X aloud in Hindi, read X aloud in English."""
    from .values import read_value
    words = [token.value for token in line.tokens if token.kind is TokenKind.WORD]
    language = ""
    if len(words) >= 2 and words[-2] == "in" and words[-1] in NAMED and "value" in captured and \
            line.tokens[-1].kind is TokenKind.WORD:
        language = NAMED[words[-1]]
    span = line.tokens[-1].span
    return SpeechStep(line, "speak", [read_value(captured["value"], line), TextLiteral(line, language, span=span)])


BUILDERS = {"speaking": build_speaking}

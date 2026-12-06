"""Reader, step 1: split each line of a program into tokens.

A token is the smallest meaningful piece of a sentence: a word, a number,
a piece of quoted text, or a punctuation mark. For example

    show "Hello, world"

becomes two tokens: the word `show` and the text `Hello, world`.

Rules from the rulebook that live here:
  * one sentence per line; blank lines are ignored
  * a line starting with "note:" is a comment
  * capital letters do not matter in words (but they do inside quoted text)
  * leading spaces (indentation) are measured, for If/Repeat/Teach blocks later
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from ..errors import AlankarError, Fix


class TokenKind(Enum):
    WORD = "word"
    NUMBER = "number"
    TEXT = "text"
    COMMA = ","
    COLON = ":"
    SEMICOLON = ";"
    POSSESSIVE = "'s"  # student's name
    LEFT_BRACKET = "("
    RIGHT_BRACKET = ")"


@dataclass(frozen=True)
class Token:
    kind: TokenKind
    text: str      # exactly as written in the program
    value: object  # words: lower-cased; numbers: int or float; text: the contents
    column: int    # 1-based position in the line

    @property
    def span(self) -> tuple[int, int]:
        """0-based start and end (exclusive) columns of this token in its line."""
        return self.column - 1, self.column - 1 + len(self.text)


@dataclass(eq=False)
class SourceLine:
    number: int          # 1-based line number in the file
    indent: int          # number of leading spaces
    text: str            # the sentence without surrounding spaces, for error messages
    tokens: list[Token]
    raw: str = ""        # the line exactly as written (token columns index into this)
    file: str = ""       # for a line of another file the program uses: that file, as the program names it

    @property
    def where(self) -> str:
        """'Line 3', or 'shapes.alk, line 3' for a line of a file the program uses."""
        return f"{self.file}, line {self.number}" if self.file else f"Line {self.number}"

    def span(self, tokens: list[Token]) -> str:
        """The original characters covered by these tokens, spacing and all."""
        return self.raw[tokens[0].span[0] : tokens[-1].span[1]]

    def text_at(self, span: tuple[int, int] | None) -> str:
        """The characters at these columns, or the whole sentence."""
        return self.raw[span[0] : span[1]] if span else self.text


_PUNCTUATION = {
    ",": TokenKind.COMMA,
    ":": TokenKind.COLON,
    ";": TokenKind.SEMICOLON,
    "(": TokenKind.LEFT_BRACKET,
    ")": TokenKind.RIGHT_BRACKET,
}
# Editors such as Word turn " into curly quotes; accept those too.
_OPEN_QUOTES = '"“”'
_CLOSE_QUOTES = '"”“'
_NUMBER = re.compile(r"\d+(?:_\d+)*(\.\d+(?:_\d+)*)?(?:[eE][+-]?\d+(?![\w.]))?")  # 1_000_000; 6.674e-11
_HYPHENATED = re.compile(r"(?i)(?:built-in|wi-fi|sha-256|sha-512|sha-1)(?![\w-])")  # (SHA-256: a fingerprint)
_HEX = re.compile(r"0[xX][0-9A-Fa-f]+(?:_[0-9A-Fa-f]+)*(?![\w.])")  # 0x48, 0xFF_FF
_VERSION = re.compile(r"\d+\.\d+\.\d+(?![\w.])")  # 1.2.3: a version, kept as one word
# A word, or a file name written as one: notes.txt, results.final.csv
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*")
# A path to a file, written as one word: lib/shapes.alk, ../data/notes.txt (it must end with .something)
_PATH = re.compile(r"(?:\.\.?|[A-Za-z_][A-Za-z0-9_.-]*)(?:[/\\][A-Za-z0-9_.-]+)+")


# An address on a website, written as one word after a space: /orders, /, /rooms/3, /style.css. It is text, the same
# as "/orders". ('10 / 2' is maths written with a symbol: there the / is followed by a space.)
_ADDRESS = re.compile(r"/(?:[A-Za-z_~%-][A-Za-z0-9_.~%-]*(?:/[A-Za-z0-9_.~%-]+)*/?)?")


def _is_address(raw: str, i: int, m) -> bool:
    if i > 0 and not raw[i - 1].isspace():
        return False
    after = raw[m.end():m.end() + 1]
    return (after == "" or after in ":,)" or after.isspace()) and (m.end() > i + 1 or after in ("", ":", ",", ")"))


# Symbols people reach for out of habit, and the words Alankar uses instead.
MATHS_SYMBOLS = {"+": "plus", "-": "minus", "*": "times", "×": "times", "/": "divided by", "÷": "divided by"}
# And for comparing (the two-character ones are looked for first).
COMPARE_SYMBOLS = {">=": "is at least", "<=": "is at most", "==": "is", "!=": "is not", "=>": "is at least",
                   "=<": "is at most", "<>": "is not", ">": "is more than", "<": "is less than", "=": "is",
                   "≥": "is at least", "≤": "is at most", "≠": "is not"}


def _spaced(raw: str, i: int, words: str, length: int = 1) -> str:
    """The replacement for raw[i:i + length], with spaces added only where the neighbours need them."""
    before = "" if i == 0 or raw[i - 1].isspace() else " "
    after = "" if i + length >= len(raw) or raw[i + length].isspace() else " "
    return before + words + after


def is_comment(stripped: str) -> bool:
    return stripped.lower().startswith("note:")


def read_lines(source: str, problems: list[AlankarError] | None = None) -> list[SourceLine]:
    """Turn a whole program into a list of meaningful lines with their tokens.

    Without `problems`, the first mistake stops reading. With it, each mistake is
    collected, that line is left out, and reading carries on.
    """
    lines: list[SourceLine] = []
    for number, raw in enumerate(source.splitlines(), start=1):
        try:
            line = read_line(number, raw)
        except AlankarError as mistake:
            if problems is None:
                raise
            problems.append(mistake)
            continue
        if line is not None:
            lines.append(line)
    return lines


def read_line(number: int, raw: str) -> SourceLine | None:
    """One line of source -> its tokens, or None for a blank line or a note."""
    stripped = raw.strip()
    if not stripped or is_comment(stripped):
        return None
    line = SourceLine(number, 0, stripped, [], raw)
    leading = raw[: len(raw) - len(raw.lstrip())]
    if "\t" in leading:
        raise AlankarError(
            "This line is moved in with a tab.",
            at=line,
            why="Alankar measures indentation in spaces, and tabs look different in every editor.",
            fix="Use four spaces instead of the tab.",
            span=(0, len(leading)),
            fixes=[Fix("Use spaces instead of the tab", leading.replace("\t", "    "))],
        )
    line.indent = len(leading)
    line.tokens = tokenize(raw, line)
    return line


def tokenize(raw: str, line: SourceLine) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        column = i + 1

        if ch.isspace():
            i += 1
            continue

        if (ch in "'’" and raw[i + 1 : i + 2].lower() == "s" and (i + 2 == len(raw) or not raw[i + 2].isalnum())
                and tokens and tokens[-1].kind is TokenKind.WORD and tokens[-1].span[1] == i):
            tokens.append(Token(TokenKind.POSSESSIVE, raw[i : i + 2], "'s", column))  # student's
            i += 2
            continue

        if ch in _OPEN_QUOTES:
            end = next((j for j in range(i + 1, len(raw)) if raw[j] in _CLOSE_QUOTES), -1)
            if end == -1:
                unfinished = raw[i:].rstrip()
                raise AlankarError(
                    "This text has no closing quote.",
                    at=line,
                    why='Text must start and end with a double quote (").',
                    fix='Add a " at the end of the text.',
                    span=(i, i + len(unfinished)),
                    fixes=[Fix("Add the closing quote", unfinished + '"')],
                )
            tokens.append(Token(TokenKind.TEXT, raw[i : end + 1], raw[i + 1 : end], column))
            i = end + 1
            continue

        if (m := _PATH.match(raw, i)) and re.search(r"\.[A-Za-z0-9]+$", m.group()):
            tokens.append(Token(TokenKind.WORD, m.group(), m.group(), column))  # lib/shapes.alk
            i = m.end()
            continue

        if m := _VERSION.match(raw, i):
            tokens.append(Token(TokenKind.WORD, m.group(), m.group(), column))
            i = m.end()
            continue

        if m := _HYPHENATED.match(raw, i):  # built-in, Wi-Fi: words with a hyphen (any other '-' is a mistake)
            tokens.append(Token(TokenKind.WORD, m.group(), m.group().lower(), column))
            i = m.end()
            continue

        if m := _HEX.match(raw, i):  # 0x48, as datasheets write addresses and registers
            tokens.append(Token(TokenKind.NUMBER, m.group(), int(m.group()[2:].replace("_", ""), 16), column))
            i = m.end()
            continue

        if m := _NUMBER.match(raw, i):
            written = m.group()
            plain = written.replace("_", "")
            value = float(plain) if "." in plain or "e" in plain.lower() else int(plain)
            tokens.append(Token(TokenKind.NUMBER, written, value, column))
            i = m.end()
            continue

        if m := _WORD.match(raw, i):
            written = m.group()
            tokens.append(Token(TokenKind.WORD, written, written.lower(), column))
            i = m.end()
            continue

        if ch in _PUNCTUATION:
            tokens.append(Token(_PUNCTUATION[ch], ch, ch, column))
            i += 1
            continue

        if ch == "/" and (m := _ADDRESS.match(raw, i)) and _is_address(raw, i, m):
            tokens.append(Token(TokenKind.TEXT, m.group(), m.group(), column))  # /orders: an address, as text
            i = m.end()
            continue

        if ch in MATHS_SYMBOLS:
            words = MATHS_SYMBOLS[ch]
            raise AlankarError(
                f"Alankar writes maths in words, not with '{ch}'.",
                at=line,
                why=f"'{ch}' is written '{words}'.",
                fix=f"Write '{words}' instead of '{ch}'.",
                span=(i, i + 1),
                fixes=[Fix(f"Change '{ch}' to '{words}'", _spaced(raw, i, words))],
            )

        symbol = raw[i:i + 2] if raw[i:i + 2] in COMPARE_SYMBOLS else ch if ch in COMPARE_SYMBOLS else None
        if symbol:
            words = COMPARE_SYMBOLS[symbol]
            raise AlankarError(
                f"Alankar compares in words, not with '{symbol}'.",
                at=line,
                why=f"'{symbol}' is written '{words}'" + (
                    " (and giving a name a value is 'is' too: 'total is 0')." if symbol == "=" else "."),
                fix=f"Write '{words}' instead of '{symbol}'.",
                span=(i, i + len(symbol)),
                fixes=[Fix(f"Change '{symbol}' to '{words}'", _spaced(raw, i, words, len(symbol)))],
            )

        raise AlankarError(
            f"I don't understand the character '{ch}'.",
            at=line,
            why="Outside of quoted text, a sentence can only contain words, numbers, commas, colons and round brackets.",
            fix='If it is meant to be shown, put it inside double quotes, like "this".',
            span=(i, i + 1),
        )
    return _two_word_fields(tokens, raw)


# Fields named by two words: after "'s", these are one word (player's x speed, a sprite's; clip's frame rate and
# clip's has sound, a video's; a processor's base speed, a battery's plugged in).
TWO_WORD_FIELDS = {("last", "day"), ("x", "speed"), ("y", "speed"), ("frame", "rate"), ("has", "sound"), ("rise", "azimuth"),
                   ("set", "azimuth"),
                   # (the system and device pillar's: the computer's processor, drives, battery and network)
                   ("base", "speed"), ("core", "usage"), ("read", "speed"), ("write", "speed"), ("plugged", "in"),
                   ("minutes", "left"), ("full", "capacity"), ("design", "capacity"), ("link", "speed"),
                   # (and a graphics card's)
                   ("memory", "activity"), ("memory", "total"), ("memory", "used"), ("memory", "free"),
                   ("power", "limit"), ("clock", "speed"), ("memory", "clock"), ("highest", "clock"),
                   ("performance", "state"), ("limited", "by"),
                   # (the security and encryption pillar's: a key pair's)
                   ("public", "key"), ("private", "key"),
                   # (the signals pillar's: a sound heard's)
                   ("scientific", "name")}


def _two_word_fields(tokens: list[Token], raw: str) -> list[Token]:
    i = 1
    while i + 1 < len(tokens):
        first, second = tokens[i], tokens[i + 1]
        if (tokens[i - 1].kind is TokenKind.POSSESSIVE and first.kind is second.kind is TokenKind.WORD
                and (first.value, second.value) in TWO_WORD_FIELDS):
            text = raw[first.span[0]:second.span[1]]
            tokens[i:i + 2] = [Token(TokenKind.WORD, text, f"{first.value} {second.value}", first.column)]
        i += 1
    return tokens

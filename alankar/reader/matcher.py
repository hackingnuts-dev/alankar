"""Reader, step 3: match each line against the pattern table and build the tree."""

from __future__ import annotations

import difflib
from typing import Callable

from ..errors import AlankarError, Fix
from .lexer import SourceLine, Token, TokenKind, read_lines
from .patterns import Pattern, Word, load_patterns
from .tree import Expr, NameRef, NumberLiteral, Program, Sentence, Set, Show, TextLiteral

Captured = dict[str, list[Token]]


def read_program(
    source: str,
    patterns: tuple[Pattern, ...] | None = None,
    problems: list[AlankarError] | None = None,
) -> Program:
    """Reader entry point: program text in, sentence tree out.

    Without `problems`, the first mistake stops reading. With it, mistakes are
    collected and every line that can be read is still read.
    """
    patterns = load_patterns() if patterns is None else patterns
    sentences = []
    for line in read_lines(source, problems):
        try:
            if line.indent:
                raise AlankarError(
                    "This line is moved in, but nothing above it starts a group of steps.",
                    at=line,
                    why="Only steps that belong to an if, repeat or teach sentence are moved in.",
                    fix="Remove the spaces at the start of the line.",
                    span=(0, line.indent),
                    fixes=[Fix("Remove the spaces at the start", "")],
                )
            sentences.append(match_line(line, patterns))
        except AlankarError as mistake:
            if problems is None:
                raise
            problems.append(mistake)
    return Program(sentences)


def find_match(line: SourceLine, patterns: tuple[Pattern, ...]) -> tuple[Pattern, Captured] | None:
    """The first form that fits this line, with the tokens each slot captured."""
    for pattern in patterns:
        captured = _match(pattern.parts, line.tokens, 0, 0, {})
        if captured is not None:
            return pattern, captured
    return None


def match_line(line: SourceLine, patterns: tuple[Pattern, ...]) -> Sentence:
    found = find_match(line, patterns)
    if found is None:
        raise _unknown_sentence(line, patterns)
    pattern, captured = found
    return _BUILDERS[pattern.sentence](line, captured)


def _match(parts, tokens, p: int, t: int, captured: Captured) -> Captured | None:
    """Try to fit tokens[t:] to parts[p:]. A slot takes the fewest tokens that let the rest fit."""
    if p == len(parts):
        return captured if t == len(tokens) else None
    part = parts[p]
    token = tokens[t] if t < len(tokens) else None
    if isinstance(part, Word):
        if token and token.kind is TokenKind.WORD and token.value == part.word:
            return _match(parts, tokens, p + 1, t + 1, captured)
        return None
    if part.name == "name":  # a name is exactly one word
        if token and token.kind is TokenKind.WORD:
            return _match(parts, tokens, p + 1, t + 1, {**captured, "name": [token]})
        return None
    for end in range(t + 1, len(tokens) + 1):  # a value needs at least one token
        result = _match(parts, tokens, p + 1, end, {**captured, part.name: tokens[t:end]})
        if result is not None:
            return result
    return None


# --- Turning matched slots into values and sentences ---------------------------

def read_value(tokens: list[Token], line: SourceLine) -> Expr:
    """A value is (for now) one piece of quoted text, one number, or one name.
    Maths ('a plus b') widens this function next."""
    span = (tokens[0].span[0], tokens[-1].span[1])
    if len(tokens) == 1:
        token = tokens[0]
        if token.kind is TokenKind.TEXT:
            return TextLiteral(line, token.value, span=span)
        if token.kind is TokenKind.NUMBER:
            return NumberLiteral(line, token.value, span=span)
        if token.kind is TokenKind.WORD:
            return NameRef(line, token.value, span=span)
    written = line.span(tokens)
    quoted = '"' + written.replace('"', "") + '"'
    raise AlankarError(
        f"I can't work out the value '{written}'.",
        at=line,
        why="A value must be text in double quotes, a number, or a name.",
        fix=f"If you meant these words to be shown as they are, put them in double quotes: {quoted}.",
        span=span,
        fixes=[Fix(f"Put {quoted} in double quotes", quoted)],
    )


def _build_show(line: SourceLine, captured: Captured) -> Show:
    return Show(line, read_value(captured["value"], line))


def _build_set(line: SourceLine, captured: Captured) -> Set:
    [name] = captured["name"]
    return Set(line, name.value, name.span, read_value(captured["value"], line))


_BUILDERS: dict[str, Callable[[SourceLine, Captured], Sentence]] = {
    "show": _build_show,
    "set": _build_set,
}


def _unknown_sentence(line: SourceLine, patterns: tuple[Pattern, ...]) -> AlankarError:
    starters = sorted({p.first_word for p in patterns if p.first_word})
    first = line.tokens[0]
    fix = f"Sentences start with a known word, such as {', '.join(starters)}."
    fixes = []
    if first.kind is TokenKind.WORD:
        close = difflib.get_close_matches(first.value, starters, n=1, cutoff=0.6)
        if close:
            fix = f"Did you mean '{close[0]}'?"
            fixes = [Fix(f"Change to '{close[0]}'", close[0])]
    return AlankarError("I don't recognise this sentence.", at=line, fix=fix, span=first.span, fixes=fixes)

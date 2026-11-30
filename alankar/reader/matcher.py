"""Reader, step 3: match each line against the pattern table and build the tree."""

from __future__ import annotations

import difflib
from typing import Callable

from ..errors import AlankarError, Fix
from .lexer import SourceLine, Token, TokenKind, read_lines
from .patterns import Pattern, Word, load_patterns
from .tree import Ask, BinaryOp, NameRef, Program, Sentence, Set, Show
from .values import read_value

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
            return _match(parts, tokens, p + 1, t + 1, {**captured, part.key: [token]})
        return None
    for end in range(t + 1, len(tokens) + 1):  # a value (or a list of names) needs at least one token
        result = _match(parts, tokens, p + 1, end, {**captured, part.key: tokens[t:end]})
        if result is not None:
            return result
    return None


# --- Turning matched slots into values and sentences ---------------------------

def _build_show(line: SourceLine, captured: Captured) -> Show:
    return Show(line, read_value(captured["value"], line))


def _build_set(line: SourceLine, captured: Captured) -> Set:
    [name] = captured["name"]
    return Set(line, name.value, name.span, read_value(captured["value"], line))


def _build_ask(line: SourceLine, captured: Captured) -> Ask:
    if "names" in captured:
        return Ask(line, read_names(captured["names"], line))
    [name] = captured["name"]
    return Ask(line, [(name.value, name.span)], read_value(captured["value"], line))


def _change(word: str, op: str):
    """'add 5 to total' means 'total is total plus 5'."""
    def build(line: SourceLine, captured: Captured) -> Set:
        [name] = captured["name"]
        target = NameRef(line, name.value, span=name.span)
        value = read_value(captured["value"], line)
        whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
        return Set(line, name.value, name.span, BinaryOp(line, op, target, value, word, span=whole))
    return build


def _build_add_two(line: SourceLine, captured: Captured) -> Set:
    """'add a and b' adds two values and remembers the answer as 'result'."""
    left, right = read_value(captured["value"], line), read_value(captured["value2"], line)
    whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
    return Set(line, RESULT, line.tokens[0].span, BinaryOp(line, "plus", left, right, "add", span=whole))


RESULT = "result"


def read_names(tokens: list[Token], line: SourceLine) -> list[tuple[str, tuple[int, int]]]:
    """'a', 'a and b', 'a, b and c' -> the names, each with where it is written."""
    names, expect_name = [], True
    for token in tokens:
        separator = token.kind is TokenKind.COMMA or (token.kind is TokenKind.WORD and token.value == "and")
        if expect_name and token.kind is TokenKind.WORD and not separator:
            names.append((token.value, token.span))
            expect_name = False
        elif not expect_name and separator:
            expect_name = True
        else:
            break
    else:
        if not expect_name:
            return names
    written = line.span(tokens)
    raise AlankarError(
        f"I can't read '{written}' as names to ask for.",
        at=line,
        why="Each name is one word. Several names are separated by 'and' or commas.",
        fix="For example: 'ask for age', or 'ask for a and b'. To ask a question, write "
            "'ask \"What is your name?\" and call it name'.",
        span=(tokens[0].span[0], tokens[-1].span[1]),
    )


_BUILDERS: dict[str, Callable[[SourceLine, Captured], Sentence]] = {
    "show": _build_show,
    "set": _build_set,
    "ask": _build_ask,
    "add": lambda line, captured: (_build_add_two if "value2" in captured else _change("add", "plus"))(line, captured),
    "subtract": _change("subtract", "minus"),
    "multiply": _change("multiply", "times"),
    "divide": _change("divide", "divide"),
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

"""Reader, step 3: match each line against the pattern table and build the tree.

A line that ends with a colon starts a group of steps (if, otherwise, the
loops, teach). The steps that belong to it are the lines below it that are
moved in further; they become its `body`:

    if age is at least 18:          <- If, body = the two shows
        show "adult"
        show "may vote"
    otherwise:                      <- attached to the If above
        show "minor"
"""

from __future__ import annotations

import difflib
from typing import Callable

from ..errors import AlankarError, Fix
from .lexer import SourceLine, Token, TokenKind, read_lines
from .patterns import Pattern, Punct, Word, load_patterns
from .tree import AddToEnd, Ask, BinaryOp, ForEach, If, NameRef, Otherwise, Program, Repeat, Sentence, Set, Show, Skip, Stop, While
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
    found: list[AlankarError] = []
    lines = read_lines(source, found if problems is not None else None)
    items: list[tuple[SourceLine, Sentence | None]] = []
    for line in lines:
        try:
            items.append((line, match_line(line, patterns)))
        except AlankarError as mistake:
            found.append(mistake)
            items.append((line, None))  # keep its place, so the lines moved in below it are still grouped
    sentences, _ = _group(items, 0, 0, found)
    found.sort(key=lambda p: (p.line or 0, (p.span or (0, 0))[0]))
    if problems is None:
        if found:
            raise found[0]
    else:
        problems.extend(found)
    return Program(sentences)


def opens_block(line: SourceLine) -> bool:
    return bool(line.tokens) and line.tokens[-1].kind is TokenKind.COLON


def _group(items, start: int, indent: int, problems: list[AlankarError]) -> tuple[list[Sentence], int]:
    """The sentences from items[start:] that are moved in by exactly `indent`, with their own steps
    gathered into them. Stops at the first line that is moved in less."""
    out: list[Sentence] = []
    i = start
    while i < len(items):
        line, sentence = items[i]
        if line.indent < indent:
            break
        if line.indent > indent:
            problems.append(_moved_in_too_far(line, indent, out))
            _, i = _group(items, i + 1, line.indent + 1, [])  # skip anything moved in under it too
            continue
        i += 1
        if opens_block(line):
            if i < len(items) and items[i][0].indent > indent:
                body, i = _group(items, i, items[i][0].indent, problems)
            else:
                body = []
                if sentence is not None:
                    problems.append(AlankarError(
                        "Nothing is moved in below this line.", at=line,
                        why="A line that ends with a colon starts a group of steps, and those steps are written "
                            "below it, moved in by four spaces.",
                        fix="Add the steps below it, each starting with four spaces.",
                    ))
            if sentence is not None:
                sentence.body = body
        if sentence is None:
            continue
        if isinstance(sentence, Otherwise):
            _attach_otherwise(sentence, out, problems)
        else:
            out.append(sentence)
    return out, i


def _attach_otherwise(otherwise: Otherwise, out: list[Sentence], problems: list[AlankarError]) -> None:
    """Put 'otherwise' (or 'otherwise if') on the end of the if just above it."""
    target = out[-1] if out and isinstance(out[-1], If) else None
    while target is not None and target.otherwise is not None:
        nested = target.otherwise
        target = nested[0] if len(nested) == 1 and isinstance(nested[0], If) and nested[0].chained else None
    if target is None:
        problems.append(AlankarError(
            "This 'otherwise' has no 'if' to belong to.", at=otherwise.line,
            why="'otherwise' gives the steps for when the condition of the if just above it is no, so it must "
                "come straight after that if's steps, as far from the left as the if itself.",
            fix="Move it to just below the steps of an if, lined up with the if.",
        ))
        return
    if otherwise.condition is None:
        target.otherwise = otherwise.body
    else:
        target.otherwise = [If(otherwise.line, otherwise.condition, otherwise.body, chained=True)]


def _moved_in_too_far(line: SourceLine, indent: int, above: list[Sentence]) -> AlankarError:
    if indent == 0:
        why = "Only steps that belong to an if, repeat or teach sentence are moved in."
    else:
        why = (f"The steps around it are moved in by {indent} spaces, and nothing above it ends with a colon "
               "to start a new group.")
    return AlankarError(
        "This line is moved in, but nothing above it starts a group of steps.",
        at=line, why=why,
        fix="Remove the spaces at the start of the line." if indent == 0 else
            f"Line it up with the steps around it ({indent} spaces).",
        span=(0, line.indent),
        fixes=[Fix("Remove the spaces at the start" if indent == 0 else "Line it up", " " * indent)],
    )


# --- Matching one line against the pattern table ------------------------------

def find_match(line: SourceLine, patterns: tuple[Pattern, ...]) -> tuple[Pattern, Captured] | None:
    """The first form that fits this line, with the tokens each slot captured."""
    for pattern in patterns:
        captured = _match(pattern.parts, line.tokens, 0, 0, {}, line, patterns)
        if captured is not None:
            return pattern, captured
    return None


def match_line(line: SourceLine, patterns: tuple[Pattern, ...]) -> Sentence:
    found = find_match(line, patterns)
    if found is None:
        raise _unknown_sentence(line, patterns)
    pattern, captured = found
    return _BUILDERS[pattern.sentence](line, captured, patterns)


def _part_of(line: SourceLine, tokens: list[Token]) -> SourceLine:
    """A piece of a line, e.g. the 'show "big"' in 'if total is more than 100, show "big"'."""
    return SourceLine(line.number, line.indent, line.span(tokens), tokens, line.raw)


def _match(parts, tokens, p: int, t: int, captured: Captured, line, patterns) -> Captured | None:
    """Try to fit tokens[t:] to parts[p:]. A slot takes the fewest tokens that let the rest fit."""
    if p == len(parts):
        return captured if t == len(tokens) else None
    part = parts[p]
    token = tokens[t] if t < len(tokens) else None
    if isinstance(part, Word):
        if token and token.kind is TokenKind.WORD and token.value == part.word:
            return _match(parts, tokens, p + 1, t + 1, captured, line, patterns)
        return None
    if isinstance(part, Punct):
        if token and token.text == part.mark:
            return _match(parts, tokens, p + 1, t + 1, captured, line, patterns)
        return None
    if part.name == "name":  # a name is exactly one word
        if token and token.kind is TokenKind.WORD:
            return _match(parts, tokens, p + 1, t + 1, {**captured, part.key: [token]}, line, patterns)
        return None
    for end in range(t + 1, len(tokens) + 1):  # other slots need at least one token
        piece = tokens[t:end]
        if part.name == "sentence" and find_match(_part_of(line, piece), patterns) is None:
            continue  # a {sentence} must itself be a sentence
        result = _match(parts, tokens, p + 1, end, {**captured, part.key: piece}, line, patterns)
        if result is not None:
            return result
    return None


# --- Turning matched slots into values and sentences ---------------------------

def _build_show(line: SourceLine, captured: Captured, patterns) -> Show:
    return Show(line, read_value(captured["value"], line))


def _build_set(line: SourceLine, captured: Captured, patterns) -> Set:
    [name] = captured["name"]
    return Set(line, name.value, name.span, read_value(captured["value"], line))


def _build_ask(line: SourceLine, captured: Captured, patterns) -> Ask:
    if "names" in captured:
        return Ask(line, read_names(captured["names"], line))
    [name] = captured["name"]
    return Ask(line, [(name.value, name.span)], read_value(captured["value"], line))


def _change(word: str, op: str):
    """'add 5 to total' means 'total is total plus 5'."""
    def build(line: SourceLine, captured: Captured, patterns) -> Set:
        [name] = captured["name"]
        target = NameRef(line, name.value, span=name.span)
        value = read_value(captured["value"], line)
        whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
        return Set(line, name.value, name.span, BinaryOp(line, op, target, value, word, span=whole))
    return build


def _build_add(line: SourceLine, captured: Captured, patterns) -> Set:
    if "value2" not in captured:
        return _change("add", "plus")(line, captured, patterns)
    # 'add a and b' adds two values and remembers the answer as 'result'.
    left, right = read_value(captured["value"], line), read_value(captured["value2"], line)
    whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
    return Set(line, RESULT, line.tokens[0].span, BinaryOp(line, "plus", left, right, "add", span=whole))


RESULT = "result"


def _build_if(line: SourceLine, captured: Captured, patterns) -> If:
    condition = read_value(captured["value"], line)
    if "sentence" in captured:  # 'if total is more than 100, show total'
        return If(line, condition, [match_line(_part_of(line, captured["sentence"]), patterns)])
    return If(line, condition)


def _build_otherwise(line: SourceLine, captured: Captured, patterns) -> Otherwise:
    return Otherwise(line, read_value(captured["value"], line) if "value" in captured else None)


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


_BUILDERS: dict[str, Callable[[SourceLine, Captured, tuple[Pattern, ...]], Sentence]] = {
    "show": _build_show,
    "set": _build_set,
    "ask": _build_ask,
    "add": _build_add,
    "subtract": _change("subtract", "minus"),
    "multiply": _change("multiply", "times"),
    "divide": _change("divide", "divide"),
    "if": _build_if,
    "otherwise": _build_otherwise,
    "repeat": lambda line, captured, patterns: Repeat(line, read_value(captured["value"], line)),
    "while": lambda line, captured, patterns: While(line, read_value(captured["value"], line)),
    "append": lambda line, captured, patterns: AddToEnd(
        line, captured["name"][0].value, captured["name"][0].span, read_value(captured["value"], line)),
    "for": lambda line, captured, patterns: ForEach(
        line, captured["name"][0].value, captured["name"][0].span, read_value(captured["value"], line)),
    "stop": lambda line, captured, patterns: Stop(line),
    "skip": lambda line, captured, patterns: Skip(line),
}


def _unknown_sentence(line: SourceLine, patterns: tuple[Pattern, ...]) -> AlankarError:
    colon = Token(TokenKind.COLON, ":", ":", len(line.raw.rstrip()) + 1)
    with_colon = SourceLine(line.number, line.indent, line.text + ":", [*line.tokens, colon], line.raw + ":")
    if not opens_block(line) and find_match(with_colon, patterns):
        end = len(line.raw.rstrip())
        return AlankarError(
            "This line starts a group of steps, so it needs a colon at the end.", at=line,
            why="The colon shows that the lines moved in below it belong to it.",
            fix="Add a : at the end of the line.", span=(end - 1, end),
            fixes=[Fix("Add the colon", line.raw.rstrip()[end - 1] + ":")],
        )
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

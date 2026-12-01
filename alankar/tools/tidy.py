"""`alankar tidy`: lays a program out the one standard way, and warns about likely mistakes.

    alankar tidy hello.alk            tidy it in place, then list any warnings
    alankar tidy hello.alk --check    only say whether it is tidy (exit code 1 if not)

Tidying only ever changes spacing, so it can't change what a program does:

  * each group of steps is moved in by exactly four spaces (tabs become spaces)
  * one space between words; none before , : ; ) or 's, and none after (
  * no spaces at the end of a line; curly quotes become straight ones
  * the word a sentence starts with is written in small letters ("Show" becomes "show")
  * at most one blank line in a row, one blank line around each taught sentence, and one new line at the end

Before anything is saved, the tidied program is read again and compared with the original, word for word
and group by group; if they differ in any way, nothing is saved.

The warnings are the compiler's own (steps that can never run), plus names that are given a value but never
used, and taught sentences that are never used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..errors import AlankarError
from ..reader.lexer import SourceLine, Token, TokenKind, is_comment, read_line
from ..reader.patterns import load_patterns

INDENT = 4
_NO_SPACE_BEFORE = {TokenKind.COMMA, TokenKind.COLON, TokenKind.SEMICOLON, TokenKind.RIGHT_BRACKET,
                    TokenKind.POSSESSIVE}


@dataclass
class TidyResult:
    text: str                      # the program, tidied
    changed_lines: int             # how many lines are different
    warnings: list[str] = field(default_factory=list)
    mistakes: list[AlankarError] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.changed_lines > 0


class TidyError(Exception):
    """Tidying would have changed the program's meaning (a problem in the tidier, never the program)."""


def _starters() -> set[str]:
    return {p.first_word for p in load_patterns() if p.first_word}


def _join(tokens: list[Token], first_word_small: bool) -> str:
    out = []
    for i, token in enumerate(tokens):
        text = token.text
        if token.kind is TokenKind.POSSESSIVE:
            text = "'s"  # student’s becomes student's
        if token.kind is TokenKind.TEXT and '"' not in token.value:
            text = f'"{token.value}"'  # “curly” quotes become straight ones
        if i == 0 and first_word_small and token.kind is TokenKind.WORD:
            text = text.lower()
        if i > 0 and token.kind not in _NO_SPACE_BEFORE and tokens[i - 1].kind is not TokenKind.LEFT_BRACKET:
            out.append(" ")
        out.append(text)
    return "".join(out)


def _depths(indents: list[int | None]) -> list[int | None]:
    """How many groups in each meaningful line is (None for blank lines and notes), from its spaces."""
    stack, depths = [0], []
    for indent in indents:
        if indent is None:
            depths.append(None)
            continue
        if indent > stack[-1]:
            stack.append(indent)
        else:
            while len(stack) > 1 and indent < stack[-1]:
                stack.pop()
            if indent > stack[-1]:  # between two levels: treat it as the inner one
                stack.append(indent)
        depths.append(len(stack) - 1)
    return depths


def _read(raw: str, number: int) -> SourceLine | None:
    leading = raw[: len(raw) - len(raw.lstrip())]
    try:
        return read_line(number, leading.replace("\t", " " * INDENT) + raw.lstrip())
    except AlankarError:
        return None


def _shape(source: str) -> list[tuple[int, list[tuple]]]:
    """What a program means to the Reader: each meaningful line's group depth and words, without spacing."""
    raws = source.splitlines()
    lines = [_read(raw, n) for n, raw in enumerate(raws, start=1)]
    depths = _depths([line.indent if line else None for line in lines])
    return [(depth, [(t.kind, t.value) for t in line.tokens]) if line else (raw.strip(),)
            for raw, line, depth in zip(raws, lines, depths) if line or (raw.strip() and not is_comment(raw.strip()))]


def tidy_text(source: str) -> str:
    """The program laid out the standard way (see the top of this file)."""
    starters = _starters()
    raws = source.replace("\r\n", "\n").split("\n")
    lines = [_read(raw, n) for n, raw in enumerate(raws, start=1)]
    depths = _depths([line.indent if line else None for line in lines])
    # a note takes the depth of the next line that means something (it is about that line)
    following = 0
    for i in range(len(raws) - 1, -1, -1):
        if depths[i] is None:
            depths[i] = following if is_comment(raws[i].strip()) else None
        else:
            following = depths[i]

    out: list[str] = []
    in_teaching = False
    for raw, line, depth in zip(raws, lines, depths):
        stripped = raw.strip()
        if not stripped:
            if out and out[-1] != "":
                out.append("")
            continue
        if line is None:  # a note, or a line the Reader can't read: kept as written, moved in to fit
            tidied = stripped
        else:
            first = line.tokens[0]
            tidied = _join(line.tokens, first.kind is TokenKind.WORD and first.value in starters)
        teaches = (line is not None and depth == 0 and line.tokens[0].value == "to"
                   and line.tokens[-1].kind is TokenKind.COLON)
        if depth == 0 and (teaches or in_teaching):
            # one blank line before a taught sentence (and the notes just above it), and after its steps
            start = len(out)
            while start > 0 and out[start - 1].startswith("note:"):
                start -= 1
            if teaches and start > 0 and out[start - 1] != "":
                out.insert(start, "")
            elif in_teaching and not is_comment(stripped) and out and out[-1] != "":
                out.append("")
            if not is_comment(stripped):
                in_teaching = teaches
        out.append(" " * (INDENT * (depth or 0)) + tidied)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n" if out else ""


def tidy(source: str, path: Path | None = None) -> TidyResult:
    """Tidy a program, check the meaning is unchanged, and find the warnings."""
    tidied = tidy_text(source)
    if _shape(tidied) != _shape(source):
        raise TidyError("tidying would have changed what the program means, so nothing was changed")
    before, after = source.replace("\r\n", "\n").split("\n"), tidied.split("\n")
    if before and before[-1] == "":
        before.pop()
    if after and after[-1] == "":
        after.pop()
    changed = sum(1 for a, b in zip(before, after) if a != b) + abs(len(before) - len(after))
    result = TidyResult(tidied, changed)
    from ..compiler import analyse
    analysis = analyse(tidied, path)
    result.mistakes = analysis.problems
    result.warnings = [str(w) for w in analysis.warnings] + _unused(analysis)
    return result


def _unused(analysis) -> list[str]:
    """Names given a value that nothing uses, and taught sentences nothing uses (in this file)."""
    from ..reader.tree import NameRef, Teach
    from ..checker.checker import _every_node
    found = []
    used: set[str] = set()

    def look(sentences) -> None:
        for node in _every_node(sentences):
            if isinstance(node, NameRef):
                used.add(node.name)
        for sentence in sentences:  # the steps of taught sentences too
            if isinstance(sentence, Teach):
                look(sentence.body)
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                if inner and not isinstance(sentence, Teach):
                    look([s for s in inner if isinstance(s, Teach)])

    look(analysis.program.sentences)
    for name, info in sorted(analysis.names.items(), key=lambda kv: kv[1].line):
        if name not in used and "." not in name and " " not in name and not name.startswith("_"):
            found.append(f"Line {info.line}: '{name}' is given a value but never used. Use it, or leave it out.")
    taught: dict[str, list] = {}
    for instance in analysis.program.instances:
        taught.setdefault(instance.template.name if instance.template else instance.teach.name, []).append(instance)
    for name, instances in taught.items():
        teach = instances[0].template or instances[0].teach
        if not teach.line.file and not any(i.called for i in instances) and name not in used:
            found.append(f"Line {teach.line.number}: '{name}' is taught but never used. Use it, or leave it out.")
    return sorted(found, key=lambda w: int(w.split(":")[0].split()[1]))


def main(paths: list[Path], check: bool = False) -> int:
    worst = 0
    for path in paths:
        if not path.exists():
            print(f"I can't find the file '{path}'.", flush=True)
            worst = max(worst, 1)
            continue
        source = path.read_text(encoding="utf-8-sig")
        try:
            result = tidy(source, path)
        except TidyError as problem:
            print(f"{path.name}: {problem}.")
            worst = max(worst, 2)
            continue
        if check:
            print(f"{path.name}: {result.changed_lines} line{'s' if result.changed_lines != 1 else ''} would change."
                  if result.changed else f"{path.name} is tidy.")
            worst = max(worst, int(result.changed))
        elif result.changed:
            path.write_text(result.text, encoding="utf-8", newline="\n")
            print(f"Tidied {path.name} ({result.changed_lines} line{'s' if result.changed_lines != 1 else ''} "
                  f"changed).")
        else:
            print(f"{path.name} is already tidy.")
        for warning in result.warnings:
            print(f"Warning: {warning}")
        for mistake in result.mistakes:
            print(mistake)
        if result.mistakes:
            worst = max(worst, 1)
    return worst

"""`alankar docs`: documentation made from the notes in a program.

    alankar docs shapes.alk               write shapes.md next to it
    alankar docs shapes.alk -o docs.md    or somewhere else

What it says comes from the program itself, so it can't fall out of date:

  * the notes at the very top of the file describe the program (or library) as a whole
  * the notes just above a taught sentence (or the first lines of its steps) describe that sentence
  * what each sentence is given and gives back, as the compiler worked it out
  * how to use it, from the program's own 'test that' lines (each one shown with what it must be)
  * fixed values ('is always'), choices, variants, and the files it uses, each with its notes

Sentences kept private to the file are left out: they aren't for anyone else to use.
"""

from __future__ import annotations

from pathlib import Path

from ..reader.lexer import is_comment
from ..reader.tree import Choices, Compare, KeepPrivate, Set, Teach, TestThat, Use, Variant


def _note(raw: str) -> str:
    return raw.strip()[len("note:"):].strip()


def _notes_above(lines: list[str], number: int) -> list[str]:
    """The notes written straight above line `number` (counting from 1), top to bottom."""
    found = []
    i = number - 2
    while i >= 0 and is_comment(lines[i].strip()):
        found.insert(0, _note(lines[i]))
        i -= 1
    return found


def _notes_below(lines: list[str], number: int) -> list[str]:
    """Notes written as the first lines of a taught sentence's steps."""
    found = []
    i = number
    while i < len(lines) and is_comment(lines[i].strip()):
        found.append(_note(lines[i]))
        i += 1
    return found


def _top_notes(lines: list[str], first_sentence: int | None) -> list[str]:
    """The notes at the very top, unless they belong to the first sentence (no blank line between)."""
    found = []
    for i, raw in enumerate(lines):
        if is_comment(raw.strip()):
            found.append(_note(raw))
        elif raw.strip() or not found:
            if raw.strip() and first_sentence == i + 1 and not (i and not lines[i - 1].strip()):
                return []  # straight above the first sentence: they describe it
            if raw.strip():
                break
        else:
            break
    return found


def _paragraph(notes: list[str]) -> str:
    return " ".join(n for n in notes if n).strip()


def _kind(kind) -> str:
    return str(kind) if kind is not None else "a value"


def _a(kind) -> str:
    text = _kind(kind)
    if text == "text":
        return text
    return text if text.startswith(("a ", "an ")) else ("an " if text[0] in "aeiou" else "a ") + text


def _uses(teach: Teach, tests: list[TestThat]) -> list[str]:
    words = teach.name.split()
    found = []
    for test in tests:
        values = [t.value for t in test.line.tokens]
        if any(values[i:i + len(words)] == words for i in range(len(values))):
            condition = test.condition
            if isinstance(condition, Compare) and condition.op == "is":
                line = test.line
                found.append(f"`{line.text_at(condition.left.span)}` is `{line.text_at(condition.right.span)}`")
            else:
                found.append(f"`{test.line.text[len('test that '):]}`")
    return found


def make_docs(source: str, path: Path) -> str:
    """The Markdown documentation of a program."""
    from ..compiler import analyse
    analysis = analyse(source, path)
    lines = source.splitlines()
    mine = [s for s in analysis.program.sentences if not s.line.file]
    first = mine[0].line.number if mine else None
    out = [f"# {path.name}", ""]
    about = _paragraph(_top_notes(lines, first))
    if about:
        out += [about, ""]
    private = {s.name for s in mine if isinstance(s, KeepPrivate)}
    instances = {i.template.name if i.template else i.teach.name: i for i in analysis.program.instances
                 if i.primary}

    tests = [s for s in mine if isinstance(s, TestThat)]
    taught = [s for s in mine if isinstance(s, Teach) and s.name not in private]
    if taught:
        out += ["## Sentences", ""]
        for teach in taught:
            out += [f"### {teach.name}", ""]
            notes = _paragraph(_notes_above(lines, teach.line.number) + _notes_below(lines, teach.line.number))
            if notes:
                out += [notes, ""]
            out += ["```alankar", teach.line.text, "```", ""]
            facts = []
            if teach.param:
                facts.append(f"- **Given:** {_a(teach.param_kind)}, called `{teach.param}` inside it")
            for name, default, _ in teach.options:
                written = default.line.text_at(default.span) if default is not None else None
                facts.append(f"- **Named value:** `{name}`" + (f" (`{written}` when it is left out)" if written else ""))
            instance = instances.get(teach.name)
            if instance is not None and instance.generator:
                facts.append(f"- **Gives each:** {_a(instance.result_kind.item)}, one at a time, when asked "
                             f"(use it like a list: `for each ... in {teach.name} ...:`)")
            elif teach.result_kind is not None:
                facts.append(f"- **Gives back:** {_a(teach.result_kind)}")
            else:
                facts.append("- **Gives back:** nothing (it does its steps)")
            examples = _uses(teach, tests)
            if examples:
                facts.append("- **Examples** (checked by `alankar test`): " + "; ".join(examples))
            out += facts + [""]

    fixed = [s for s in mine if isinstance(s, Set) and s.constant and s.name not in private]
    if fixed:
        out += ["## Fixed values", ""]
        for value in fixed:
            notes = _paragraph(_notes_above(lines, value.line.number))
            out.append(f"- `{value.line.text}`" + (f": {notes}" if notes else ""))
        out.append("")

    kinds = [s for s in mine if isinstance(s, (Choices, Variant))]
    if kinds:
        out += ["## Kinds of value", ""]
        for kind in kinds:
            notes = _paragraph(_notes_above(lines, kind.line.number))
            out.append(f"- `{kind.line.text}`" + (f": {notes}" if notes else ""))
        out.append("")

    used = [s for s in mine if isinstance(s, Use)]
    if used:
        out += ["## Files it uses", ""] + [f"- `{u.line.text}`" for u in used] + [""]

    if analysis.problems:
        out += ["## Mistakes", "", "The compiler found mistakes, so some of the above may be incomplete:", ""]
        out += [f"- {p}" for p in analysis.problems] + [""]
    out.append(f"*Made by `alankar docs {path.name}` from the notes in the program.*")
    return "\n".join(out) + "\n"


def main(path: Path, output: Path | None = None) -> int:
    if not path.exists():
        print(f"I can't find the file '{path}'.")
        return 1
    text = make_docs(path.read_text(encoding="utf-8-sig"), path)
    output = output or path.with_suffix(".md")
    output.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {output}")
    return 0

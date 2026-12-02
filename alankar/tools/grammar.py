"""Generate the editor colouring grammar (TextMate format) from the pattern table.

    python -m alankar.tools.grammar editor/vscode/syntaxes/alankar.tmLanguage.json

The grammar is never edited by hand: add a sentence to patterns/ and run this,
and every editor that reads TextMate grammars (VS Code, Sublime, GitHub's
highlighter, ...) colours it. A test checks the committed file is up to date.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..reader.patterns import PatternTable, Slot, Word, load_table
from ..reader.values import OPERATOR_JOINING_WORDS, YES_NO_WORDS

CONSTANT_WORDS = set(YES_NO_WORDS) | {"nothing"}  # coloured as fixed values, like numbers

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
QUOTES = '["“”]'


def _words(words) -> str:
    return "|".join(re.escape(w) for w in sorted(words))


def generate(table: PatternTable | None = None) -> dict:
    table = table or load_table()
    starters, joining = set(), set()
    name_first, word_then_name = set(), set()  # "{name} is ..." and "set {name} ..."
    for form in table.patterns:
        parts = form.parts
        for i, part in enumerate(parts):
            if isinstance(part, Word):
                (starters if i == 0 else joining).add(part.word)
        if len(parts) >= 2:
            a, b = parts[0], parts[1]
            if isinstance(a, Slot) and a.name in ("name", "target") and isinstance(b, Word):
                name_first.add(b.word)
            if isinstance(a, Word) and isinstance(b, Slot) and b.name in ("name", "names", "target"):
                word_then_name.add(a.word)

    keyword = "keyword.control.sentence.alankar"
    variable = "variable.other.definition.alankar"
    repository: dict[str, dict] = {
        "note": {"name": "comment.line.note.alankar", "match": r"^\s*(?i:note:).*$"},
        "text": {"name": "string.quoted.double.alankar", "begin": QUOTES, "end": f"{QUOTES}|$"},
        # an address on a website, written as it is: /orders, / (the reader's own rule: alankar/reader/lexer.py)
        "address": {"name": "string.unquoted.address.alankar",
                    "match": r"(?:(?<=\s)|^)/(?:(?:[A-Za-z_~%-][A-Za-z0-9_.~%-]*(?:/[A-Za-z0-9_.~%-]+)*/?)(?=$|[\s:,)])"
                             r"|(?=$|[:,)]))"},
        "number": {"name": "constant.numeric.alankar", "match": r"\b\d+(\.\d+)?\b"},
        "constant": {"name": "constant.language.alankar", "match": rf"\b(?i:({_words(CONSTANT_WORDS)}))\b"},
    }
    order = ["note", "text", "address", "number", "constant"]
    if name_first:
        repository["name-then-word"] = {
            "match": rf"^\s*({NAME})\s+(?i:({_words(name_first)}))\b",
            "captures": {"1": {"name": variable}, "2": {"name": keyword}},
        }
        order.append("name-then-word")
    if word_then_name:
        repository["word-then-name"] = {
            "match": rf"^\s*(?i:({_words(word_then_name)}))\s+({NAME})\b",
            "captures": {"1": {"name": keyword}, "2": {"name": variable}},
        }
        order.append("word-then-name")
    repository["sentence-word"] = {
        "match": rf"^\s*(?i:({_words(starters)}))\b",
        "captures": {"1": {"name": keyword}},
    }
    repository["joining-word"] = {
        "name": "keyword.operator.word.alankar",
        "match": rf"\b(?i:({_words((joining | OPERATOR_JOINING_WORDS) - starters)}))\b",
    }
    order += ["sentence-word", "joining-word"]

    return {
        "$schema": "https://raw.githubusercontent.com/martinring/tmlanguage/master/tmlanguage.json",
        "name": "Alankar",
        "scopeName": "source.alankar",
        "comment": "Generated from alankar/patterns by `python -m alankar.tools.grammar`. Do not edit by hand.",
        "patterns": [{"include": f"#{key}"} for key in order],
        "repository": repository,
    }


def render(table: PatternTable | None = None) -> str:
    return json.dumps(generate(table), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m alankar.tools.grammar <output.tmLanguage.json>", file=sys.stderr)
        return 2
    out = Path(argv[0])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

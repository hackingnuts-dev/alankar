"""`alankar rulebook`: the rules an AI assistant follows to write correct Alankar.

Made from what `alankar write` teaches its own AI (writer.py: the rules, the pattern table's sentences and the
maths), so it never drifts from the language: a sentence added to the pattern table is in the rulebook too.
Assistants that work through `alankar mcp` get it from its tools; `alankar new` puts it in each new project as
ALANKAR-RULES.md, for assistants that read files.
"""

from __future__ import annotations

import re

from .. import __version__
from ..reader.patterns import PatternTable, load_table
from .writer import language_guide, maths_guide, system_prompt

RULES_START = "Rules:\n"
SENTENCES_START = "\nThe sentences:\n"

WORKING = """\
How to work:
- Alankar files end in .alk. One program is one file (it can use sentences taught in other .alk files beside it).
- Before writing, read these rules. To find the sentence for something, search the sentences (the 'reference'
  tool, or the list at the end of this rulebook); use only sentences that are listed.
- After every change, check the program ('alankar check FILE', or the 'check' tool) and fix every mistake it
  reports, in its own words, before anything else. Never leave a mistake for the person.
- Add 'test that ...' lines for the sentences a program teaches, and run them ('alankar test FILE').
- Run a program only when the person wants it run ('alankar run FILE', or the 'run' tool, which asks the person
  and runs it in a sandbox). A program that asks questions needs its answers given as its input.
- Build it to share it: 'alankar build FILE' (this computer), 'alankar build for linux FILE', 'alankar build for
  web FILE' (a folder with a page), 'alankar build for esp32 FILE' (or uno, pico).
- If a build says a pillar isn't installed, tell the person the 'alankar install ...' command it names: it says
  the download's size and licence and asks them first. Never install anything yourself.
- Be honest about what Alankar can't do yet: say so, rather than writing something that only looks right.
"""


def writing_rules(table: PatternTable | None = None) -> str:
    """The rules part of what `alankar write` teaches its AI: from "Rules:" up to the list of sentences."""
    prompt = system_prompt(table)
    start, end = prompt.index(RULES_START), prompt.index(SENTENCES_START)
    return prompt[start + len(RULES_START):end].strip("\n") + "\n"


def rulebook(table: PatternTable | None = None, part: str = "all") -> str:
    """The rulebook as Markdown. part: "rules" (how to work, the rules and the maths), "sentences" (every
    sentence), or "all"."""
    table = table or load_table()
    head = (f"# The Alankar rulebook (Alankar {__version__})\n\n"
            "Alankar is a programming language written in plain English sentences, one per line. It builds fast "
            "programs for Windows, Linux, the web and small boards. This rulebook is for AI assistants that write "
            "Alankar: it is made from the language itself, so everything in it is true for this version.\n\n")
    rules = (f"## How to work\n\n{WORKING}\n## Rules\n\n{writing_rules(table)}\n"
             f"## Maths and joining, inside any value\n\n{maths_guide()}\n")
    sentences = f"## The sentences\n\nEvery sentence Alankar knows. The first form of each is the usual one.\n\n" \
                f"{language_guide(table)}\n"
    if part == "rules":
        return head + rules
    if part == "sentences":
        return head + sentences
    return head + rules + "\n" + sentences


CHOOSING = "Choosing sentences:\n"
TOPIC_SIZE = 700   # (a rule longer than this is about one pillar or kind of program: a topic of its own)


def _rule_items(table: PatternTable | None = None) -> tuple[str, list[str]]:
    """The rules before "Choosing sentences:", and each of its items (without the "- ")."""
    rules = writing_rules(table)
    start = rules.index(CHOOSING)
    items = [item.rstrip("\n") for item in re.split(r"(?m)^- ", rules[start + len(CHOOSING):]) if item.strip()]
    return rules[:start], items


def topic_name(item: str) -> str:
    """A topic's name: its first words, up to the first colon or bracket ("A game", "Shapes")."""
    return re.split(r"[:(]", item, maxsplit=1)[0].strip().rstrip(".")


def topics(table: PatternTable | None = None) -> list[str]:
    return [topic_name(item) for item in _rule_items(table)[1] if len(item) > TOPIC_SIZE]


def basics(table: PatternTable | None = None) -> str:
    """What an assistant reads first: how to work, the rules every program follows, the short rules for choosing
    sentences, the maths words, and the topics it can ask for (each pillar's rules)."""
    from ..reader.values import OPERATORS
    start, items = _rule_items(table)
    short = "".join(f"- {item}\n" for item in items if len(item) <= TOPIC_SIZE)
    maths = "; ".join(o.written for o in OPERATORS)
    listed = "\n".join(f"- {name}" for name in topics(table))
    return (f"# The Alankar rulebook (Alankar {__version__}): the basics\n\n## How to work\n\n{WORKING}\n"
            f"## Rules\n\n{start}{CHOOSING}{short}\n"
            f"## Maths and joining (search the reference for any of them to see what it means)\n\n{maths}\n\n"
            f"## Topics (ask for one by name for its rules: a window, a website, a game, shapes and more)\n\n"
            f"{listed}\n")


def topic(name: str, table: PatternTable | None = None) -> str:
    """The rules of one topic (or of every rule mentioning the words, if no topic is named so)."""
    items = _rule_items(table)[1]
    wanted = name.lower().strip()
    found = [item for item in items if topic_name(item).lower() == wanted] or \
            [item for item in items if wanted and topic_name(item).lower().startswith(wanted)] or \
            [item for item in items if wanted and wanted in topic_name(item).lower()] or \
            [item for item in items if wanted and wanted in item.lower()]
    if not found:
        return f"No rule is about '{name}'. The topics are:\n" + "\n".join(f"- {t}" for t in topics(table))
    return "\n".join(f"- {item}" for item in found[:6])


def search(words: str, most: int = 8, table: PatternTable | None = None) -> str:
    """The sentences and maths that best match the words searched for (in their names, meanings, forms and
    examples), as the rulebook writes them."""
    from ..reader.values import OPERATORS
    table = table or load_table()
    wanted = [w for w in re.findall(r"[a-z0-9]+", words.lower()) if len(w) > 1]
    if not wanted:
        return "Give some words to search for, such as 'read a file' or 'window button'."
    scored = []
    for s in table.sentences:
        name = s.name.lower()
        text = " ".join([s.meaning, *(f.written for f in s.forms), *s.examples]).lower()
        score = sum(5 * (w in name) + min(text.count(w), 5) for w in wanted)
        if score:
            forms = "\n".join(f"    {f.written}" for f in s.forms)
            examples = "\n".join(f"    {e}" for e in s.examples)
            scored.append((score, f"{s.name}: {s.meaning}\n  Forms (the first is the usual one):\n{forms}\n"
                                  f"  Examples:\n{examples}"))
    for o in OPERATORS:
        text = f"{o.written} {o.meaning} {o.example}".lower()
        score = sum(5 * (w in o.written.lower()) + min(text.count(w), 5) for w in wanted)
        if score:
            scored.append((score, f"maths: {o.written}: {o.meaning}\n  example: {o.example}"))
    if not scored:
        return f"Nothing in Alankar mentions '{words}'. It may not have it yet: say so to the person."
    scored.sort(key=lambda pair: -pair[0])
    return "\n\n".join(text for _, text in scored[:max(1, most)])

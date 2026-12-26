"""docs/reference/: every sentence in Alankar, grouped by topic, made from the pattern table
(alankar/patterns/core.patterns), so it can never go out of date.

    python -m alankar.tools.reference            writes docs/reference/
    python -m alankar.tools.reference --check    says whether docs/reference/ is up to date (a test runs this)

Each sentence in the table has a name ("show"), what it means, its examples and every form it can be written in;
the reference shows all of them. The only thing written here by hand is which topic each sentence belongs to
(TOPICS), and a sentence added to the table without one is an error, so the reference always has every sentence.

The files are Markdown with a small header (front matter: title, order, description), for the documentation
website to use as they are.
"""

from __future__ import annotations

import sys
from pathlib import Path

from ..reader.patterns import PatternTable, Slot, load_table
from ..own_folder import OWN_FOLDER
from ..reader.values import OPERATORS

ROOT = OWN_FOLDER
FOLDER = ROOT / "docs" / "reference"

# (file name, title, what it is about, the table's sentence names in the order shown)
TOPICS: list[tuple[str, str, str, list[str]]] = [
    ("basics", "Showing, names and values", "Showing things, giving names values, and how a program works",
     ["show", "same_line", "set", "always", "unpack", "freeze", "inspect", "mode"]),
    ("maths", "Maths on names", "Changing the number a name holds, and algebra",
     ["add", "subtract", "multiply", "divide", "symbols"]),
    ("asking", "Asking the person", "Asking the person using the program to type something", ["ask"]),
    ("decisions", "Decisions", "Doing different steps in different cases",
     ["if", "otherwise", "depending", "when", "make"]),
    ("repeating", "Repeating", "Doing steps again and again", ["repeat", "while", "for", "stop", "skip"]),
    ("lists-and-records", "Lists, tables and records", "Many values together, and new kinds of value",
     ["append", "remove", "choices", "variant", "remember"]),
    ("sentences", "Your own sentences", "Teaching Alankar new sentences, and using code written in other languages",
     ["teach", "give", "private", "use"]),
    ("problems-and-tests", "Problems and tests", "When something goes wrong, and checking a program works",
     ["try", "fail", "test", "pretend", "exit"]),
    ("files", "Files and folders", "Reading and writing files, and tidying folders",
     ["write", "read", "folders", "planning", "relocating", "undoing"]),
    ("windows", "Windows and buttons", "Programs with windows, buttons and text boxes",
     ["window", "control", "event", "windows"]),
    ("internet", "The internet and websites", "Getting web pages, and making a website",
     ["get", "serve", "request", "reply", "website", "live"]),
    ("at-the-same-time", "Time, waiting and doing things at once", "Waiting, timing, and doing several things at once",
     ["wait", "measure", "together", "start", "send"]),
    ("ai", "AI and networks", "Asking an AI, and networks that learn",
     ["ai", "network", "train", "save", "consult"]),
    ("games", "Games", "Games: a window drawn 60 times a second, sprites, keys and sounds",
     ["game", "frame", "fill", "draw", "animate", "hide", "face", "move", "apply", "bounce", "keep", "pressed",
      "full", "closing"]),
    ("sound-and-video", "Sound, music, video and speech", "Playing sounds and videos, and speaking aloud",
     ["play", "sound", "pausing", "going", "saving", "speaking", "listening"]),
    ("design", "Design and 3D", "Making shapes for 3D printing and design",
     ["hole", "carve", "join", "round", "moving", "rotating", "scaling", "export", "viewing"]),
    ("schedules", "Schedules and notifications", "Steps that run at set times, and notifications",
     ["scheduling", "notification", "cancelling"]),
    ("the-computer", "Other programs and the computer", "Running other programs, using them, and the computer",
     ["run", "programs", "record", "allow", "hardware"]),
    ("security", "Security", "Encrypting files and keeping keys", ["encrypting", "keysaving"]),
    ("documents", "Documents and printing", "Printing", ["printing"]),
    ("cloud", "The cloud", "What programs make in the cloud", ["cleaning"]),
    ("healthcare", "Healthcare scans", "Scans (an educational tool)", ["scan"]),
    ("robots-and-boards", "Robots and boards", "Robots, and boards such as an Arduino",
     ["robot", "board", "happens", "pin"]),
    ("low-level", "Debugging and the machine", "Pausing to look inside, processor instructions, and Alankar OS",
     ["pause", "machine", "power"]),
]

SLOTS = {
    "value": "a value: quoted text, a number, a name, or maths with them",
    "name": "one name",
    "names": "one or more names, with \"and\" or commas between them",
    "target": "a name, or a field of one (student's age)",
    "words": "one or more plain words (the name of a sentence you taught)",
    "file": "a file name: notes.txt, \"my notes.txt\", or a name holding one",
    "sentence": "a whole sentence",
}


class ReferenceError(Exception):
    """The topics and the pattern table don't match."""


def _check_topics(table: PatternTable) -> None:
    listed = [name for *_, names in TOPICS for name in names]
    known = [s.name for s in table.sentences]
    missing = [n for n in known if n not in listed]
    unknown = [n for n in listed if n not in known]
    twice = sorted({n for n in listed if listed.count(n) > 1})
    if missing or unknown or twice:
        raise ReferenceError(
            "alankar/tools/reference.py's TOPICS doesn't match the pattern table:"
            + (f" these sentences have no topic: {', '.join(missing)}." if missing else "")
            + (f" these aren't in the table: {', '.join(unknown)}." if unknown else "")
            + (f" these are in two topics: {', '.join(twice)}." if twice else ""))


def _form(written: str) -> str:
    return f"`{written}`"


def _front(title: str, order: int, description: str) -> list[str]:
    return ["---", f'title: "{title}"', f"order: {order}", f'description: "{description}"', "generated: true", "---",
            ""]


NOTICE = ("*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. "
          "Don't edit it by hand: change the table and run that again. A test checks it is up to date.*")


def pages(table: PatternTable | None = None) -> dict[str, str]:
    """Every file of docs/reference/, by name, with its text."""
    table = table or load_table()
    _check_topics(table)
    made: dict[str, str] = {}
    index = _front("Reference", 0, "Every sentence in Alankar, grouped by topic, with an example of each") + [
        "# Reference: every sentence in Alankar", "", NOTICE, "",
        "Each topic lists its sentences. For each one: what it does, examples, and every way it can be written. In "
        "the ways it can be written, words in curly brackets are gaps you fill in:", ""]
    index += [f"- `{{{slot}}}`: {meaning}" for slot, meaning in SLOTS.items()]
    index += ["", "A line that ends with a colon starts a group of steps, written below it and moved in by four "
              "spaces. Maths and everything else that can go inside a value (plus, joined with, the length of, ...) "
              "is listed in [What can go inside a value](values.md).", "", "| Topic | What it is about | Sentences |",
              "| --- | --- | --- |"]
    for order, (file, title, about, names) in enumerate(TOPICS, start=1):
        index.append(f"| [{title}]({file}.md) | {about} | {len(names)} |")
        page = _front(f"Reference: {title}", order, about) + [f"# {title}", "", about + ".", "", NOTICE, ""]
        page += ["Sentences on this page: " + ", ".join(f"[{n}](#{n.replace('_', '-')})" for n in names) + ".", ""]
        for name in names:
            sentence = table.sentence(name)
            page += [f"## {name.replace('_', '-')}", "", sentence.meaning, "", "Examples:", "", "```alankar fragment"]
            page += list(sentence.examples)
            page += ["```", "", "Every way to write it (the first is the usual one):", ""]
            page += [f"- {_form(form.written)}" for form in sentence.forms]
            slots = sorted({p.name for form in sentence.forms for p in form.parts if isinstance(p, Slot)})
            if slots:
                page += ["", "Gaps: " + "; ".join(f"`{{{s}}}` is {SLOTS[s]}" for s in slots) + "."]
            page.append("")
        made[f"{file}.md"] = "\n".join(page).rstrip() + "\n"
    index.append(f"| [What can go inside a value](values.md) | Maths, text, lists, dates and more, written inside a "
                 f"value | {len(OPERATORS)} |")
    made["values.md"] = _values_page(len(TOPICS) + 1)
    made["index.md"] = "\n".join(index).rstrip() + "\n"
    return made


def _values_page(order: int) -> str:
    """Everything that can be written inside a value (alankar/reader/values.py: OPERATORS)."""
    about = "Maths, text, lists, dates and more, written inside a value"
    page = _front("Reference: What can go inside a value", order, about) + [
        "# What can go inside a value", "",
        "A value is not only a number, a name or quoted text: it can be worked out, in words. Each of these goes "
        "wherever a value does (after `show`, after `is`, in a condition, ...). They are listed in "
        "`alankar/reader/values.py`, from which this page is made.", "",
        NOTICE.replace("the pattern table, `alankar/patterns/core.patterns`", "`alankar/reader/values.py`")
              .replace("change the table", "change that list"), "",
        "| Written | What it does | Example |", "| --- | --- | --- |"]
    for o in OPERATORS:
        page.append(f"| `{o.written}` | {o.meaning.replace('|', '\\|')} | `{o.example.replace('|', '\\|')}` |")
    return "\n".join(page).rstrip() + "\n"


def write(folder: Path = FOLDER) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in pages().items():
        path = folder / name
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    for old in folder.glob("*.md"):  # a topic that was renamed or removed
        if old not in written:
            old.unlink()
    return written


def out_of_date(folder: Path = FOLDER) -> list[str]:
    """The files of docs/reference/ that aren't what the pattern table makes now."""
    wanted = pages()
    there = {p.name for p in folder.glob("*.md")} if folder.is_dir() else set()
    stale = [n for n, text in wanted.items()
             if not (folder / n).exists() or (folder / n).read_text(encoding="utf-8") != text]
    return sorted(stale + [n for n in there if n not in wanted])


def main(argv: list[str]) -> int:
    if "--check" in argv:
        stale = out_of_date()
        if stale:
            print("docs/reference/ is out of date: " + ", ".join(stale) + ". Run: python -m alankar.tools.reference",
                  file=sys.stderr)
            return 1
        print("docs/reference/ is up to date.")
        return 0
    for path in write():
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

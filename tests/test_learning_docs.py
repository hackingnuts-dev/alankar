"""Every example in the learning documentation is built and run, and what it shows must be exactly what the page
says, so the documentation can never be wrong. Also: docs/reference/ is what the pattern table makes now.

Where the examples are: README.md, docs/learn/*.md and docs/cookbook/*.md. In them, a fenced block whose first word
is "alankar" is a program:

    ```alankar                 built and run; the ```output block after it is exactly what it shows
    ```alankar mistake         refused by Alankar (or stopped while running); the ```error block after it is the
                               message, exactly
    ```alankar build-only      built, not run (it opens a window, or uses the internet or an AI, which a test
                               can't do on every computer): the page says so in words next to it

and these belong to the program next to them:

    ```input                   (after the program) what the person types, one answer a line
    ```output                  (after the program) what it shows
    ```error                   (after a mistake) Alankar's message
    ```file sales.csv          (before the program) a file it reads, put beside it first
    ```page https://...        (before the program) what the web page at that address gives it
    ```ai-answer               (before the program) what the AI answers it

The last two use Alankar's own "while testing, pretend ..." sentences: the test puts them in front of the program
and builds it as 'alankar test' does, so a program that uses the internet or an AI runs for real, on any computer,
with no internet, no key and no cost, and its output is checked like any other.

Every page also starts with front matter (title, order, description), for the documentation website, and every
link to another page of the documentation must lead to a file that is there.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from alankar.compiler import build, to_instructions
from alankar.errors import AlankarError, BuildError

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs" / "learn").glob("*.md")),
         *sorted((ROOT / "docs" / "cookbook").glob("*.md"))]
FENCE = re.compile(r"^```(.*)$")


@dataclass
class Example:
    page: Path
    line: int
    kind: str                  # "run", "mistake" or "build-only"
    source: str
    files: dict[str, str] = field(default_factory=dict)
    pretend: list[str] = field(default_factory=list)   # 'while testing, pretend ...' lines put in front of it
    typed: str = ""
    output: str | None = None
    error: str | None = None

    @property
    def name(self) -> str:
        return f"{self.page.relative_to(ROOT).as_posix()}:{self.line}"


def blocks(text: str) -> list[tuple[int, str, str]]:
    """The fenced blocks of a Markdown page: (line, what follows the fence, text). A fence may be moved in (inside
    a numbered list): then its lines are moved in as much, and that much is taken off each."""
    found, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        opened = FENCE.match(lines[i].lstrip(" "))
        if opened:
            indent = len(lines[i]) - len(lines[i].lstrip(" "))
            info, start, body = opened.group(1).strip(), i + 1, []
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                line = lines[i]
                assert not line.strip() or line[:indent] == " " * indent, f"line {i + 1}: not moved in as its fence"
                body.append(line[indent:])
                i += 1
            found.append((start, info, "\n".join(body) + ("\n" if body else "")))
        i += 1
    return found


def examples(page: Path) -> list[Example]:
    made: list[Example] = []
    waiting_files: dict[str, str] = {}
    waiting_pretend: list[str] = []
    for line, info, body in blocks(page.read_text(encoding="utf-8")):
        words = info.split()
        if not words:
            continue
        if words[0] == "file":
            waiting_files[" ".join(words[1:])] = body
        elif words[0] == "page":
            waiting_pretend.append(f"while testing, pretend the page at {text_value(words[1])} says "
                                   f"{text_value(body.rstrip(chr(10)))}")
        elif words[0] == "ai-answer":
            waiting_pretend.append(f"while testing, pretend the AI answers {text_value(body.rstrip(chr(10)))}")
        elif words[0] == "alankar":
            kind = {"": "run", "mistake": "mistake", "build-only": "build-only"}.get(" ".join(words[1:]))
            if kind is None:
                raise AssertionError(f"{page.name}:{line}: '```{info}' isn't a kind of example this test knows")
            made.append(Example(page, line, kind, body, waiting_files, waiting_pretend))
            waiting_files, waiting_pretend = {}, []
        elif words[0] in ("input", "output", "error"):
            if not made:
                raise AssertionError(f"{page.name}:{line}: a ```{words[0]} block with no program before it")
            setattr(made[-1], "typed" if words[0] == "input" else words[0], body)
    return made


def text_value(text: str) -> str:
    """Text written as an Alankar value: quoted, with quote marks and new lines joined in."""
    pieces = []
    for n, line in enumerate(text.split("\n")):
        if n:
            pieces.append("a new line")
        for m, part in enumerate(line.split('"')):
            if m:
                pieces.append("a quote mark")
            if part:
                pieces.append(f'"{part}"')
    return " joined with ".join(pieces) if pieces else '""'


EXAMPLES = [e for page in PAGES if page.exists() for e in examples(page)]


def test_there_are_examples_and_each_says_what_it_does():
    assert len(EXAMPLES) >= 100, len(EXAMPLES)
    for e in EXAMPLES:
        if e.kind == "run":
            assert e.output is not None, f"{e.name}: a program with no ```output block after it"
        elif e.kind == "mistake":
            assert e.error is not None, f"{e.name}: a mistake with no ```error block after it"
        else:
            assert e.output is None and e.error is None, f"{e.name}: built only, so it has no output to show"


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: e.name)
def test_the_example_does_what_the_page_says(example: Example, tmp_path: Path):
    for name, text in example.files.items():
        (tmp_path / name).write_text(text, encoding="utf-8", newline="\n")
    if example.kind == "mistake":
        try:
            to_instructions(example.source)
        except AlankarError as mistake:
            assert str(mistake).strip() == example.error.strip()
            return
    source = "".join(line + "\n" for line in example.pretend) + example.source
    try:
        built = build(source, tmp_path / "example.exe", path=tmp_path / "example.alk", testing=bool(example.pretend))
    except BuildError as missing:  # (a pillar this computer hasn't installed yet: the page's example is about it)
        if "Run 'alankar install" not in str(missing):
            raise
        pytest.skip(str(missing))
    if example.kind == "build-only":
        assert built.exe.exists()
        return
    run = subprocess.run([str(built.exe)], input=example.typed.encode("utf-8"), capture_output=True, timeout=60,
                         cwd=tmp_path)
    shown = run.stdout.decode("utf-8").replace("\r\n", "\n")
    said = run.stderr.decode("utf-8").replace("\r\n", "\n")
    if example.kind == "mistake":  # (found only while it runs: the program stops with the message)
        assert run.returncode != 0, f"it ran without the mistake: {shown}"
        if example.pretend:  # (the 'pretend' lines went first: the page's lines are counted without them)
            said = re.sub(r"(?m)^Line (\d+):", lambda m: f"Line {int(m.group(1)) - len(example.pretend)}:", said)
        assert said.strip() == example.error.strip()
        return
    assert run.returncode == 0, said
    if example.pretend:  # (built as 'alankar test' builds it, it ends by counting its tests: it has none)
        summary = "0 tests: 0 passed, 0 failed.\n"
        assert shown.endswith(summary), shown
        shown = shown.removesuffix(summary)
    assert shown == example.output


def test_every_page_has_front_matter_for_the_website():
    for page in PAGES[1:]:
        text = page.read_text(encoding="utf-8")
        assert text.startswith("---\n"), f"{page.name}: no front matter"
        header = text.split("---\n", 2)[1]
        for key in ("title:", "order:", "description:"):
            assert f"\n{key}" in "\n" + header, f"{page.name}: its front matter has no {key}"


def test_every_link_to_another_page_leads_somewhere():
    link = re.compile(r"\]\(([^)#\s]+)(#[^)]*)?\)")
    for page in [*PAGES, *sorted((ROOT / "docs" / "reference").glob("*.md"))]:
        for target, _ in link.findall(page.read_text(encoding="utf-8")):
            if "://" in target or target.startswith("mailto:"):
                continue
            assert (page.parent / target).exists(), f"{page.relative_to(ROOT)}: the link to {target} leads nowhere"


def test_the_reference_is_what_the_pattern_table_makes():
    from alankar.tools.reference import out_of_date
    stale = out_of_date()
    assert not stale, f"docs/reference/ is out of date ({stale}): run 'python -m alankar.tools.reference'"


def test_every_sentence_in_the_table_has_a_topic_in_the_reference():
    from alankar.reader.patterns import load_table
    from alankar.tools.reference import _check_topics
    _check_topics(load_table())

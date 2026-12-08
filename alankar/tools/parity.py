"""`alankar parity`: how much of Python, Java and Rust can Alankar already do?

Every concept from the plan's three "Concept checklist" sections has one small
test program in tests/parity/. Its facts live in `note:` lines at the top, so
the program is the single source of truth:

    note: concept: Variables and assignment
    note: means: Give a name a value and use it later.
    note: languages: Python, Java, Rust
    note: alankar: total is 5
    note: wording: plan            (or "proposed": the plan has no sentence for this yet)
    note: source: [Checklist part 1, 2. Variables and types](https://...)
    note: by design: <why Alankar does this differently>     (only if it does)
    note: command: alankar check   (tooling concepts: this exact command must exist)

next to what the program must do:
    NAME.out   exactly what it prints (anything it writes as it stops is included)
    NAME.err   or: the exact mistake the compiler must report instead
    NAME.warn  optional, with NAME.out: the exact warning the compiler must give (it still builds)
    NAME.in    optional: what the person types
    NAME.linux.out  optional: what it prints on Linux instead, where that is different by design (a program
                    about the kind of computer it is built for). tests/edge has NAME.linux.exit too.

The status is never written by hand. Each program is checked, built and run:
  working              it does exactly what NAME.out / NAME.err say
                       (and its command exists, if it names one)
  not built yet        it doesn't yet
  different by design  the plan deliberately does this another way; the
                       program shows the Alankar way instead

    alankar parity                  print the table and a total
    alankar parity --details        also say why each concept isn't working
    alankar parity --markdown FILE  also write the table as Markdown (CONCEPTS.md)
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ..compiler import analyse, build, read_source
from ..errors import AlankarError, BuildError
from ..own_folder import OWN_FOLDER
from ..platforms import WindowsOnlyForNow, reason

PARITY_DIR = OWN_FOLDER / "tests" / "parity"
PLAN_URL = "https://claude.ai/artifact/9P5WQWnNCbtKx4CwRwEcDS"

WORKING = "working"
NOT_BUILT = "not built yet"
BY_DESIGN = "different by design"
WINDOWS_ONLY = "Windows only, for now"  # (on Linux: it uses a pillar built for Windows only, so far: platforms.py)
STATUSES = (WORKING, NOT_BUILT, BY_DESIGN, WINDOWS_ONLY)
_FIELDS = {"concept": "name", "means": "means", "languages": "languages", "alankar": "alankar",
           "wording": "wording", "by design": "by_design", "command": "command"}


@dataclass
class Concept:
    path: Path
    name: str = ""
    means: str = ""
    languages: str = ""
    alankar: str = ""
    wording: str = "plan"
    sources: list[str] = field(default_factory=list)
    by_design: str = ""
    command: str = ""
    status: str = ""
    why_not: str = ""  # when it doesn't do what it should: the first mistake, or what differed
    windows_only: str = ""  # on Linux, when it uses a pillar that is Windows only for now: which, and Linux's way

    @property
    def does_what_it_should(self) -> bool:
        return self.why_not == ""

    @property
    def proposed(self) -> bool:
        return self.wording == "proposed"


class ParityFileError(Exception):
    """A parity test is missing something it needs (a problem for language authors)."""


def read_concept(path: Path) -> Concept:
    concept = Concept(path)
    for raw in read_source(path).splitlines():
        line = raw.strip()
        if not line.lower().startswith("note:"):
            continue
        key, colon, value = line[len("note:"):].strip().partition(":")
        key = key.strip().lower()
        if not colon:
            continue
        value = value.strip()
        if key == "source":
            concept.sources.append(value)
        elif key in _FIELDS:
            setattr(concept, _FIELDS[key], value)
    missing = [f"note: {k}" for k, f in (("concept", "name"), ("languages", "languages"), ("alankar", "alankar"))
               if not getattr(concept, f)]
    if not concept.sources:
        missing.append("note: source")
    if concept.wording not in ("plan", "proposed"):
        missing.append("note: wording (plan or proposed)")
    if not (path.with_suffix(".out").exists() or path.with_suffix(".err").exists()):
        missing.append(f"{path.stem}.out or {path.stem}.err")
    if missing:
        raise ParityFileError(f"{path.name}: missing {', '.join(missing)}")
    return concept


def expected_file(path: Path, suffix: str, system: str | None = None) -> Path:
    """NAME.out (or .exit, ...), or for Linux NAME.linux.out if there is one: what the program does there instead,
    by design. system: the one it runs on ("linux" or "windows"); left out, this one."""
    system = system or ("linux" if sys.platform.startswith("linux") else "windows")
    if system == "linux" and (on_linux := path.parent / f"{path.stem}.linux{suffix}").exists():
        return on_linux
    return path.with_suffix(suffix)


def expected_output(path: Path, system: str | None = None) -> Path:
    return expected_file(path, ".out", system)


def load_concepts(directory: Path = PARITY_DIR) -> list[Concept]:
    return [read_concept(p) for p in sorted(directory.glob("*.alk"))]


def known_commands() -> set[str]:
    """Every `alankar <command>` that exists today."""
    from .cli import command_names
    return {f"alankar {name}" for name in command_names()}


def try_concept(concept: Concept, work: Path, commands: set[str]) -> Concept:
    """Check, build and run one concept's program, and fill in its status."""
    source = read_source(concept.path)
    analysis = analyse(source, concept.path)
    problems = analysis.problems
    expected_warning = concept.path.with_suffix(".warn")
    if expected_warning.exists():
        expected = expected_warning.read_text(encoding="utf-8").strip()
        found = str(analysis.warnings[0]) if analysis.warnings else "(no warning given)"
        if found != expected:
            concept.why_not = f"warns {found!r}, expected {expected!r}"
    expected_err = concept.path.with_suffix(".err")
    if expected_err.exists():
        expected = expected_err.read_text(encoding="utf-8").strip()
        found = str(problems[0]) if problems else "(no mistake reported)"
        if found != expected:
            concept.why_not = f"reports {found!r}, expected {expected!r}"
    elif problems:
        concept.why_not = str(problems[0])
    elif not concept.why_not:
        typed = concept.path.with_suffix(".in")
        try:
            exe = build(source, work / (concept.path.stem + ".exe"), path=concept.path).exe
            run = subprocess.run([str(exe)], input=typed.read_bytes() if typed.exists() else b"",
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30, cwd=work)
            printed = run.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
            expected = expected_output(concept.path).read_text(encoding="utf-8")
            if printed != expected:
                concept.why_not = f"prints {printed!r}, expected {expected!r}"
        except WindowsOnlyForNow as refused:
            concept.windows_only = reason(refused.entry)
        except (AlankarError, BuildError, subprocess.TimeoutExpired) as problem:
            concept.why_not = f"could not build or run it: {problem}"
    if concept.command and concept.command not in commands:
        concept.why_not = (concept.why_not + "; " if concept.why_not else "") + f"no command '{concept.command}' yet"
    concept.status = (BY_DESIGN if concept.by_design else NOT_BUILT if not concept.does_what_it_should else
                      WINDOWS_ONLY if concept.windows_only else WORKING)
    return concept


def survey(directory: Path = PARITY_DIR) -> list[Concept]:
    concepts = load_concepts(directory)
    commands = known_commands()
    from ..workfolders import work_folder
    with work_folder("alankar-parity-") as work:
        return [try_concept(c, work, commands) for c in concepts]


def totals(concepts: list[Concept]) -> str:
    counts = {s: sum(c.status == s for c in concepts) for s in STATUSES}
    share = round(100 * counts[WORKING] / len(concepts)) if concepts else 0
    return (f"Total: {len(concepts)} concepts. {counts[WORKING]} working ({share}%), "
            f"{counts[NOT_BUILT]} not built yet, {counts[BY_DESIGN]} different by design"
            + (f", {counts[WINDOWS_ONLY]} Windows only for now." if counts[WINDOWS_ONLY] else "."))


PROPOSED_NOTE = "* proposed wording: the plan has no sentence for this yet."


def _sentence(c: Concept) -> str:
    return c.alankar + (" *" if c.proposed else "")


def render_table(concepts: list[Concept], details: bool = False, width: int = 0) -> str:
    header = ("Concept", "Languages that have it", "Alankar sentence", "Status")
    rows = [(c.name, c.languages, _sentence(c), c.status) for c in concepts]
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(4)]
    limits = [44, 26, 52, 19]
    widths = [min(w, m) for w, m in zip(widths, limits)]

    def line(cells) -> str:
        cells = [c if len(c) <= w else c[: w - 3] + "..." for c, w in zip(cells, widths)]
        return "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()

    out = [line(header), line(["-" * w for w in widths])]
    for concept, row in zip(concepts, rows):
        out.append(line(row))
        if details and concept.by_design:
            out.append(f"    by design: {concept.by_design}")
        if details and not concept.does_what_it_should:
            out.append(f"    not yet: {concept.why_not}")
        if details and concept.windows_only:
            out.append(f"    {concept.windows_only}")
    out += ["", totals(concepts), PROPOSED_NOTE]
    return "\n".join(out)


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render_markdown(concepts: list[Concept]) -> str:
    out = [
        "# Concepts: Alankar compared with Python, Java and Rust",
        "",
        "Every concept from the three \"Concept checklist\" sections of the "
        f"[master plan]({PLAN_URL}), merged into one list with duplicates removed. Where several checklist "
        "items (or reference chapters) name the same idea, they are one row here, and every place it came "
        "from is linked under Sources.",
        "",
        "Each concept has a small test program in [tests/parity/](tests/parity/), written with the plan's "
        "own sentences. The status comes from building and running that program, never from hand:",
        "",
        "- **working**: it compiles and does exactly what its expected-output file says",
        "- **not built yet**: it doesn't yet",
        "- **different by design**: the plan deliberately does it another way; the reason is given, and the "
        "test shows the Alankar way",
        "",
        "Sentences marked * are proposed wording: the plan has no sentence for that concept yet.",
        "",
        "The plan's last checklist group, the standard libraries of each language, is not listed: the plan "
        "gives them their own parity pass later, module by module.",
        "",
        "Generated by `alankar parity --markdown CONCEPTS.md`. Don't edit this file by hand: change "
        "tests/parity/ and regenerate it. A test checks it is up to date.",
        "",
        totals(concepts),
        "",
        "| Concept | What it means | Languages that have it | Alankar sentence | Status | Test | Sources |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in concepts:
        status = f"{c.status}: {c.by_design}" if c.by_design else c.status
        test = f"[{c.path.stem}](tests/parity/{c.path.name})"
        out.append(f"| {_cell(c.name)} | {_cell(c.means)} | {_cell(c.languages)} | "
                   f"`{_cell(c.alankar)}`{' *' if c.proposed else ''} | {_cell(status)} | {test} | "
                   f"{'<br>'.join(_cell(s) for s in c.sources)} |")
    out.append("")
    return "\n".join(out)


def main(details: bool = False, markdown: Path | None = None) -> int:
    try:
        concepts = survey()
    except ParityFileError as problem:
        print(f"Parity tests problem: {problem}", file=sys.stderr)
        return 2
    if not concepts:
        print(f"No parity tests found in {PARITY_DIR}.", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(errors="replace")
    print(render_table(concepts, details))
    if markdown:
        markdown.write_text(render_markdown(concepts), encoding="utf-8", newline="\n")
        print(f"\nWrote {markdown}")
    return 0

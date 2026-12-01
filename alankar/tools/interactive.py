"""`alankar interactive`: type one sentence at a time and see what it does straight away.

    alankar> total is 5
    alankar> total times 2
    10
    alankar> to double a number:
    ...          give back number times 2
    ...
    alankar> show double total
    10

Each sentence is added to a program that grows as you type, and the whole program is built and run again
(Alankar programs are always compiled, so this is the same machine code 'alankar run' makes). Only what the
new sentence shows is shown. A value on its own ('total times 2') is shown, and isn't kept. A sentence with
a mistake is explained and not kept, so the program so far always works. Answers typed for 'ask' are
remembered, so earlier questions aren't asked again.

Commands: 'exit', 'start again' (forget everything), 'the program so far', 'help'.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from ..compiler import analyse, build
from ..errors import AlankarError, BuildError
from ..reader.tree import Ask

WELCOME = ("Alankar interactive: type a sentence and press Enter to see what it does.\n"
           "A line ending in ':' starts a group of steps: type them, then an empty line to finish.\n"
           "Type a value on its own (such as 2 plus 3) to see it. Type 'help' for more, or 'exit' to leave.")
HELP = ("Every sentence you type is added to a program that is built and run again, so you only see what the new "
        "sentence shows.\n"
        "  the program so far    show every sentence kept so far\n"
        "  start again           forget them all\n"
        "  exit                  leave (so does Ctrl+Z then Enter)")
SHOWING = ("show", "print", "display", "say")


class Session:
    def __init__(self, work: Path, ask=input, say=print):
        self.work = work
        self.kept: list[str] = []      # the program so far
        self.answers: list[str] = []   # what was typed for its 'ask' sentences, in order
        self.printed = ""              # what the program so far shows
        self.ask, self.say = ask, say
        self.runs = 0

    # --- one entry -------------------------------------------------------------------------
    def enter(self, lines: list[str]) -> None:
        """A sentence (or a sentence and its group of steps) typed by the person."""
        entry = lines
        problems = self._problems(entry)
        if problems and len(lines) == 1 and not lines[0].rstrip().endswith(":"):
            as_value = [f"show {lines[0].strip()}"]  # a value on its own: show it
            if not self._problems(as_value):
                entry, problems = as_value, []
        if problems:
            for problem in problems:
                self.say(_explained(problem, len(self.kept)))
            return
        keep = not all(line.split(maxsplit=1)[0].lower() in SHOWING for line in entry if not line[:1].isspace())
        prompts, typed = self._answers_for(entry)
        answers = self.answers + typed
        program = self.kept + entry
        try:
            shown, stopped, code = self._run(program, answers)
        except BuildError as problem:
            self.say(f"Build problem: {problem}")
            return
        new = shown[len(self.printed):] if shown.startswith(self.printed) else shown
        for prompt in prompts:  # these questions were asked here already
            new = new.replace(prompt, "", 1)
        if new:
            self.say(new.rstrip("\n"))
        if stopped:
            self.say(_without_line(stopped.strip(), len(self.kept)))
        if code != 0:
            if keep:
                self.say("(That sentence stopped the program, so it isn't kept.)")
            return
        if keep:
            self.kept += entry
            self.answers = answers
            self.printed = shown

    def _problems(self, entry: list[str]) -> list[AlankarError]:
        analysis = analyse("\n".join(self.kept + entry) + "\n", self.work / "interactive.alk")
        first = len(self.kept) + 1
        return [p for p in analysis.problems if p.line is None or p.line >= first]

    def _answers_for(self, entry: list[str]) -> tuple[list[str], list[str]]:
        """Ask the person, here, for the answers the new sentence's 'ask' will want: (the questions, the answers)."""
        analysis = analyse("\n".join(self.kept + entry) + "\n", self.work / "interactive.alk")
        prompts, answers = [], []
        for sentence in _every_sentence(analysis.program.sentences):
            if isinstance(sentence, Ask) and sentence.line.number > len(self.kept):
                for name, _ in sentence.names:
                    question = sentence.question
                    prompt = (question.line.text_at(question.span).strip('"') + " " if question is not None
                              else name.replace("_", " ") + "? ")
                    prompts.append(prompt)
                    answers.append(self.ask(prompt))
        return prompts, answers

    def _run(self, program: list[str], answers: list[str]) -> tuple[str, str, int]:
        self.runs += 1
        exe = self.work / f"interactive{self.runs % 2}.exe"  # two names: the last one may still be closing
        build("\n".join(program) + "\n", exe, path=self.work / "interactive.alk")
        typed = "".join(a + "\n" for a in answers).encode("utf-8")
        result = subprocess.run([str(exe)], input=typed, capture_output=True, timeout=600, cwd=self.work)
        shown = result.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        return shown, result.stderr.decode("utf-8", "replace"), result.returncode


def _every_sentence(sentences):
    for sentence in sentences:
        yield sentence
        for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
            yield from _every_sentence(inner)


def _explained(problem: AlankarError, kept: int) -> str:
    """A mistake, saying which line only if it is in a group of steps (the line number means nothing here)."""
    if problem.line is not None and problem.line > kept + 1:
        return f"In '{problem.sentence}': {problem.explanation()}"
    return problem.explanation()


def _without_line(message: str, kept: int) -> str:
    """A message the program stopped with, without the 'Line 12: ...' it starts with."""
    if message.startswith("Line ") and "'. " in message:
        return message.split("'. ", 1)[1]
    return message


def _read_entry(read) -> list[str] | None:
    """One sentence, or a sentence ending in ':' with its steps (until an empty line). None: the end."""
    try:
        first = read("alankar> ")
    except EOFError:
        return None
    lines = [first.rstrip()]
    depth_needed = first.rstrip().endswith(":")
    while depth_needed:
        try:
            more = read("...      ")
        except EOFError:
            break
        if not more.strip():
            break
        if not more[:1].isspace():
            more = "    " + more  # steps are moved in, even when typed at the left
        lines.append(more.rstrip())
    return lines


def main(read=input, say=print) -> int:
    say(WELCOME)
    with tempfile.TemporaryDirectory(prefix="alankar-interactive-") as work:
        session = Session(Path(work), ask=read, say=say)
        while True:
            entry = _read_entry(read)
            if entry is None:
                say("")
                return 0
            command = entry[0].strip().lower().rstrip(".")
            if not command:
                continue
            if command in ("exit", "quit", "bye", "stop"):
                return 0
            if command == "help":
                say(HELP)
            elif command == "start again":
                session = Session(Path(work), ask=read, say=say)
                say("Forgotten. Starting again.")
            elif command == "the program so far":
                say("\n".join(session.kept) if session.kept else "(nothing yet)")
            else:
                try:
                    session.enter(entry)
                except subprocess.TimeoutExpired:
                    say("That took too long (more than 10 minutes), so it was stopped.")
                sys.stdout.flush()

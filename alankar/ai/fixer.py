"""Fix with AI: an AI fixes a program the person already has, until the checker finds no mistakes and it runs for
10 seconds without a problem (Alankar Studio's AI > Fix this program with AI; 'alankar ask-ai fix').

The AI is given everything a person would look at: the whole program, every mistake the checker finds, what went
wrong when it last ran (the output panel, and a fresh test run), the files in the program's folder (the sounds and
pictures it can use), Alankar's built-in placeholders, and what the person says it should do. Each try is checked,
then test-run (alankar/tools/probe.py: a game hidden, for 10 seconds of game time); what went wrong goes back to
the AI, until it works or the tries run out. Each try is said as it happens. The result only goes into the editor
(where Ctrl+Z puts back what was there): it is never saved by this.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .openrouter import AIError
from .writer import CANNOT, extract_program, system_prompt

Chat = Callable[[list[dict]], str]
RUN_SECONDS = 10
FILES_LISTED = 60          # (a folder with more: the first 60, and how many more)
OUTPUT_LINES = 40          # (of what it showed when it last ran: the end, where a problem is)
MEDIA = {".wav": "sound", ".ogg": "sound", ".mp3": "sound", ".flac": "sound", ".png": "picture", ".jpg": "picture",
         ".jpeg": "picture", ".bmp": "picture", ".gif": "picture"}
SKIPPED = {".exe", ".obj", ".o", ".pdb", ".ilk", ".lib", ".dll", ".so", ".tmp"}


@dataclass
class Try:
    program: str
    said: str          # what came of it, in one line (as shown in Studio)


@dataclass
class FixResult:
    program: str                 # the last program (the one that works, when it does)
    clean: bool                  # the checker found no mistakes
    ran: bool                    # and it ran for RUN_SECONDS without a problem (or wasn't test-run)
    problems: list[str] = field(default_factory=list)   # what is still wrong, if anything
    tries: list[Try] = field(default_factory=list)
    asked: bool = True           # False: nothing needed fixing, so the AI wasn't asked


def project_files(folder: Path) -> list[str]:
    """The files beside the program, as the AI is told about them: 'hit.wav (sound, 6.5 KB)', one folder down."""
    found = []
    for path in sorted(folder.rglob("*"), key=lambda p: (len(p.relative_to(folder).parts), str(p).lower())):
        relative = path.relative_to(folder)
        if (not path.is_file() or len(relative.parts) > 2 or path.suffix.lower() in SKIPPED
                or any(part.startswith((".", "__")) for part in relative.parts)):
            continue
        what = MEDIA.get(path.suffix.lower())
        size = path.stat().st_size
        shown = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} bytes"
        found.append(f"{relative.as_posix()} ({what + ', ' if what else ''}{shown})")
    if len(found) > FILES_LISTED:
        found = found[:FILES_LISTED] + [f"... and {len(found) - FILES_LISTED} more"]
    return found


def built_in_assets() -> str:
    from .. import assets
    sounds = ", ".join(a.name for a in assets.SOUNDS)
    pictures = ", ".join(a.name for a in assets.PICTURES)
    return (f"Alankar has built-in placeholder sounds ({sounds}) and pictures ({pictures}). A game whose sound or "
            "picture file is missing still runs (it warns, and draws a magenta square for a picture), so don't remove "
            "a sound or picture just because its file is missing: the person makes it with 'alankar assets missing'.")


def fix_request(program: str, name: str, expected: str, problems: list[str], last_output: str, files: list[str],
                ran: str = "") -> str:
    """The message that asks for a fix: all of it, in the order a person would read it."""
    parts = ["Fix this Alankar program" + (f" ({name})" if name else "") + "."]
    parts.append("What it should do: " + (expected.strip() or "(not said: make it work as it is clearly meant to, "
                                                               "keeping everything it does)"))
    parts.append(f"The program:\n```alankar\n{program.rstrip()}\n```")
    if problems:
        parts.append("The Alankar checker found these mistakes:\n" + "\n".join(f"- {p}" for p in problems))
    else:
        parts.append("The Alankar checker finds no mistakes in it.")
    if ran:
        parts.append(f"A test run: {ran}")
    lines = [line for line in last_output.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    if lines:
        shown = lines[-OUTPUT_LINES:]
        cut = len(lines) - len(shown)
        parts.append("When it last ran, Alankar Studio showed" + (f" (the last {len(shown)} lines)" if cut else "")
                     + ":\n```\n" + "\n".join(shown) + "\n```")
    parts.append("Files in its folder: " + ("; ".join(files) if files else "none besides the program."))
    parts.append(built_in_assets())
    parts.append("Send the whole corrected program in one ```alankar code block. Change only what is needed, and "
                 "keep everything else it does.")
    return "\n\n".join(parts)


def _changed_lines(before: str, after: str) -> int:
    """Lines added, taken out or changed (a changed line once)."""
    import difflib
    matcher = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal")


def fix_program(path: Path, source: str, expected: str = "", last_output: str = "", *, ask: Chat,
                progress: Callable[[str], None] | None = None, attempts: int = 4, small_model: bool = False,
                test_run: bool = True, seconds: float = RUN_SECONDS, guide: str | None = None) -> FixResult:
    """Fix the program at PATH (its text: SOURCE, which may be newer than the file) with the AI behind ASK."""
    from ..compiler import analyse
    from ..tools.probe import probe
    say = progress or (lambda _message: None)
    path = Path(path).resolve()

    def check(program: str) -> tuple[list[str], str]:
        """Its mistakes, and (when it has none, and it is test-run) how its test run went: problems, said."""
        problems = [str(p) for p in analyse(program, path=path).problems]
        if problems:
            n = len(problems)
            return problems, f"the checker found {n} mistake{'s' if n != 1 else ''}."
        if not test_run:
            return [], "the checker found no mistakes."
        said = probe(path, seconds, source=program)
        if said.ok:
            return [], "no mistakes, and " + said.summary()[0].lower() + said.summary()[1:]
        shown = (said.errors.strip() or said.output.strip()).split("\n")[-12:]
        return ([f"When it ran: {said.summary()}"] + ([f"What it said: {chr(10).join(shown)}"] if shown != [""] else []),
                "no mistakes, but " + said.summary()[0].lower() + said.summary()[1:])

    say("Checking the program" + (f" and test-running it for {seconds:g} seconds" if test_run else "") + "...")
    problems, said = check(source)
    say(f"As it is: {said}")
    if not problems and not expected.strip():
        return FixResult(source, True, True, [], [], asked=False)

    if guide is None:
        if small_model:
            from .compact import compact_guide
            guide = compact_guide(expected + "\n" + source)
        else:
            guide = system_prompt()
    request = fix_request(source, path.name, expected, problems, last_output, project_files(path.parent),
                          ran="" if not test_run else said)
    messages = [{"role": "system", "content": guide}, {"role": "user", "content": request}]
    opening = len(messages)
    result = FixResult(source, False, False, problems)
    before = source
    for attempt in range(1, attempts + 1):
        say(f"Try {attempt} of {attempts}: asking the AI...")
        reply = ask(messages)
        if reply.strip().upper().startswith(CANNOT):
            raise AIError("The AI says this can't be done in Alankar yet: " + reply.strip()[len(CANNOT):].strip())
        program = extract_program(reply)
        if not program.strip():
            problems, said = ["The reply had no program in it."], "the reply had no program in it."
        else:
            problems, said = check(program)
            changed = _changed_lines(before, program)
            said = f"{changed} line{'s' if changed != 1 else ''} changed; {said}"
        say(f"Try {attempt}: {said}")
        result.tries.append(Try(program, said))
        if program.strip():
            result.program = program
        if not problems:
            result.clean = result.ran = True
            result.problems = []
            return result
        result.problems = problems
        if small_model:   # (only the latest program and what is wrong: a small model's memory is short)
            del messages[opening:]
            reply = f"```alankar\n{program}```" if program.strip() else reply
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": "That isn't right yet:\n" + "\n".join(f"- {p}" for p in problems)
                                        + "\nFix it and send the whole corrected program, in one ```alankar code "
                                          "block."},
        ]
    result.clean = not any(not p.startswith("When it ran:") and not p.startswith("What it said:")
                           for p in result.problems)
    return result

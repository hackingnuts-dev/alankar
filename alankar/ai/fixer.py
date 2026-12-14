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

import re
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
LINES_AT_MOST = 6          # mistakes on this many lines or fewer: just those lines are asked for...
PROGRAM_AT_LEAST = 15      # ...in a program at least this long
# (Studio shows every change before it is applied, and the person can reject any: so nothing else may move)
ONLY_WHAT_IS_ASKED = ("Change only what the person asked for and what the mistakes need. Leave every other line "
                      "exactly as it is: its words, names, numbers, colours, sizes, notes and spacing. Don't tidy, "
                      "rename or improve anything else. The person sees each change before it is applied, and can "
                      "reject any.")
SURE_FIX = re.compile(r"Change '[^a-zA-Z0-9 ]{1,2}' to '[a-z ]+'$")   # (the reader's symbol fixes: '-' to 'minus')


@dataclass
class Try:
    program: str
    said: str          # what came of it, in one line (as shown in Studio)


@dataclass
class FixResult:
    program: str                 # the best program: the one that works, or the try with the fewest problems
    clean: bool                  # the checker found no mistakes
    ran: bool                    # and it ran for RUN_SECONDS without a problem (or wasn't test-run)
    problems: list[str] = field(default_factory=list)   # what is still wrong, if anything
    tries: list[Try] = field(default_factory=list)
    asked: bool = True           # False: nothing needed fixing, so the AI wasn't asked
    improved: bool = True        # False: no try was better than the program as it was (it is left as it was)
    without_ai: bool = False     # True: Alankar's own quick fixes were enough, so the AI wasn't asked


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
                ran: str = "", only_lines: list[int] | None = None) -> str:
    """The message that asks for a fix: all of it, in the order a person would read it. With only_lines, the
    program is shown with its line numbers, and just those lines are asked for."""
    parts = ["Fix this Alankar program" + (f" ({name})" if name else "") + "."]
    parts.append("What it should do: " + (expected.strip() or "(not said: make it work as it is clearly meant to, "
                                                               "keeping everything it does)"))
    if only_lines:
        numbered = "\n".join(f"{i:>4}| {line}" for i, line in enumerate(program.rstrip().splitlines(), 1))
        parts.append(f"The program, with its line numbers (the numbers and '| ' aren't part of it):\n```\n{numbered}"
                     "\n```")
    else:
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
    if only_lines:
        shown = ", ".join(str(n) for n in only_lines)
        parts.append(f"The mistakes are on line{'s' if len(only_lines) != 1 else ''} {shown}; every other line is "
                     "right and stays as it is. Send only the corrected lines, in one ```alankar code block, each as "
                     "'Line N: ' and the corrected line, for example:\n```alankar\nLine 12: change speed to minus 600"
                     "\n```\nDon't send the other lines, and don't add or take out lines.")
    else:
        parts.append("Send the whole corrected program in one ```alankar code block. " + ONLY_WHAT_IS_ASKED)
    return "\n\n".join(parts)


def mistake_lines(problems: list[str]) -> list[int] | None:
    """The lines the mistakes are on, if every one names its line ('Line 22: ...'); None if any doesn't (a test
    run's problem, say)."""
    numbers = []
    for problem in problems:
        found = re.match(r"Line (\d+):", problem)
        if not found:
            return None
        numbers.append(int(found.group(1)))
    return sorted(set(numbers))


def lines_wanted(program: str, problems: list[str]) -> list[int] | None:
    """The lines to ask for on their own, or None to ask for the whole program: just the lines, when the mistakes
    are on a few named lines of a longer program, so a model can't rewrite (and break) the rest."""
    lines = mistake_lines(problems)
    if not lines or len(lines) > LINES_AT_MOST or len(program.splitlines()) < PROGRAM_AT_LEAST:
        return None
    return lines


def apply_lines(program: str, reply: str) -> str | None:
    """The program with the reply's 'Line N: ...' lines put in (each keeping the indent its line had); None if the
    reply has none."""
    found = re.findall(r"^[ \t>*`-]*Line (\d+):[ \t]?(.*?)[ \t`]*$", reply, re.M)
    if not found:
        return None
    lines = program.splitlines()
    for number, text in found:
        at = int(number) - 1
        if 0 <= at < len(lines):
            indent = lines[at][:len(lines[at]) - len(lines[at].lstrip())]
            lines[at] = indent + text.strip()
    return "\n".join(lines) + "\n"


def apply_quick_fixes(program: str, path: Path | None = None, rounds: int = 50) -> tuple[str, int]:
    """The program with Alankar's own quick fixes put in (the ones the editor offers, such as 'minus' for '-' and
    'is at most' for '<='), one at a time and checked again after each, so every line number and column stays
    right; and how many were put in. Only the sure ones: a symbol written in words. The others are guesses
    (putting words in quotes, a name it might be) that a person would weigh, and those are left to the AI."""
    from ..compiler import analyse
    applied = 0
    for _ in range(rounds):
        lines = program.split("\n")
        for problem in analyse(program, path=path).problems:
            at = (problem.line or 0) - 1
            if (problem.file or not problem.span or len(problem.fixes) != 1 or not 0 <= at < len(lines)
                    or not SURE_FIX.match(problem.fixes[0].title)):
                continue
            start, end = problem.span
            if end > len(lines[at]):
                continue
            lines[at] = lines[at][:start] + problem.fixes[0].replacement + lines[at][end:]
            program, applied = "\n".join(lines), applied + 1
            break
        else:
            break
    return program, applied


def best_lines(before: str, after: str, path: Path | None = None) -> str:
    """Of the lines AFTER changed from BEFORE (same number of lines, a few changed), the ones worth keeping: every
    combination is checked, and the one with the fewest mistakes wins (then the fewest changes). A mistake on one
    line can make right lines below look wrong; a model asked for those lines too 'fixes' them, and this puts
    them back."""
    from itertools import combinations
    from ..compiler import analyse
    old, new = before.split("\n"), after.split("\n")
    if len(old) != len(new):
        return after
    changed = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    if not 1 < len(changed) <= LINES_AT_MOST:
        return after
    best, fewest = after, len(analyse(after, path=path).problems)
    for size in range(1, len(changed)):
        for chosen in combinations(changed, size):
            lines = list(old)
            for i in chosen:
                lines[i] = new[i]
            program = "\n".join(lines)
            count = len(analyse(program, path=path).problems)
            if count < fewest:
                best, fewest = program, count
        if fewest == 0:
            break
    return best


def _score(problems: list[str]) -> tuple[int, int]:
    """Smaller is better: the checker's mistakes first, then whether a test run went wrong."""
    ran_wrong = any(p.startswith(("When it ran:", "What it said:")) for p in problems)
    return len([p for p in problems if not p.startswith(("When it ran:", "What it said:"))]), int(ran_wrong)


def _changed_lines(before: str, after: str) -> int:
    """Lines added, taken out or changed (a changed line once)."""
    import difflib
    matcher = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal")


def fix_program(path: Path, source: str, expected: str = "", last_output: str = "", *, ask: Chat,
                progress: Callable[[str], None] | None = None, attempts: int = 4, small_model: bool = False,
                test_run: bool = True, seconds: float = RUN_SECONDS, guide: str | None = None,
                pictures: list | None = None) -> FixResult:
    """Fix the program at PATH (its text: SOURCE, which may be newer than the file) with the AI behind ASK.
    pictures (pictures.py): go with each fresh question, and so with every try."""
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
    wanted = bool(expected.strip() or pictures)   # (pictures say what is wanted, too)
    if not problems and not wanted:
        return FixResult(source, True, True, [], [], asked=False)

    # Alankar's own suggestions first (free, and sure): what is left goes to the AI.
    start, quick = source, 0
    if problems:
        fixed, quick = apply_quick_fixes(source, path)
        if quick:
            fixed_problems, fixed_said = check(fixed)
            if _score(fixed_problems) < _score(problems):
                say(f"Alankar's own suggestions: {quick} change{'s' if quick != 1 else ''}; {fixed_said}")
                start, problems, said = fixed, fixed_problems, fixed_said
                if not problems and not wanted:
                    return FixResult(start, True, True, [], [], without_ai=True)
            else:
                quick = 0

    if guide is None:
        if small_model:
            from .compact import compact_guide
            guide = compact_guide(expected + "\n" + start)
        else:
            guide = system_prompt()
    files = project_files(path.parent)
    # The best so far (to begin with, the program as it was): each try that is better takes its place, and a try
    # that isn't better is dropped, the next one starting again from the best. So the result is never worse than
    # what was there.
    best, best_problems, best_said = start, problems, said
    result = FixResult(start, False, False, problems)
    messages: list[dict] = []
    for attempt in range(1, attempts + 1):
        only = lines_wanted(best, best_problems)
        # (a fresh question about the best program: always for just its lines or for a small model, whose memory
        # is short, and whenever the last try wasn't better; otherwise the conversation goes on)
        if not messages:
            messages = [{"role": "system", "content": guide},
                        {"role": "user", "content": fix_request(best, path.name, expected, best_problems, last_output,
                                                                files, ran=best_said if test_run else "",
                                                                only_lines=only)}]
            if pictures:
                messages[-1]["pictures"] = list(pictures)
        say(f"Try {attempt} of {attempts}: asking the AI" + (f" for line{'s' if len(only) != 1 else ''} "
                                                             f"{', '.join(map(str, only))}" if only else "") + "...")
        reply = ask(messages)
        if reply.strip().upper().startswith(CANNOT):
            raise AIError("The AI says this can't be done in Alankar yet: " + reply.strip()[len(CANNOT):].strip())
        program = (apply_lines(best, reply) if only else None) or extract_program(reply)
        if only and program.strip():
            program = best_lines(best, program, path)
        if not program.strip():
            problems, said = ["The reply had no program in it."], "the reply had no program in it."
        else:
            problems, said = check(program)
            changed = _changed_lines(best, program)
            said = f"{changed} line{'s' if changed != 1 else ''} changed; {said}"
        better = bool(program.strip()) and _score(problems) < _score(best_problems)
        if not problems:
            say(f"Try {attempt}: {said}")
            result.tries.append(Try(program, said))
            result.program, result.problems, result.clean, result.ran = program, [], True, True
            return result
        if not better:
            said += " Not better: the next try starts again from the best so far."
        say(f"Try {attempt}: {said}")
        result.tries.append(Try(program, said))
        if better:
            best, best_problems, best_said = program, problems, said.split("; ", 1)[-1]
        if better and not only and not small_model:
            messages += [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": "That isn't right yet:\n" + "\n".join(f"- {p}" for p in problems)
                                            + "\nFix it and send the whole corrected program, in one ```alankar code "
                                              "block. " + ONLY_WHAT_IS_ASKED},
            ]
        else:
            messages = []
    result.program, result.problems = best, best_problems
    result.improved = best != source
    result.clean = not any(not p.startswith("When it ran:") and not p.startswith("What it said:")
                           for p in result.problems)
    return result

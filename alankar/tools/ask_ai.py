"""'alankar ask-ai': what Alankar Studio's Ask AI runs (studio/windows/ask_ai.c). Studio starts it only when Ask AI
is turned on and the person asks; nothing here runs, or sends anything, otherwise.

    alankar ask-ai models PROVIDER                          the models to choose from (one per line, the default first)
    alankar ask-ai estimate PROVIDER MODEL REQUEST          the rough cost, before anything is sent (one line of JSON)
    alankar ask-ai write PROVIDER MODEL REQUEST PROGRAM     ask, check, fix; the program written to PROGRAM
    alankar ask-ai fix-estimate PROVIDER MODEL PROGRAM EXPECTED OUTPUT [--no-run]   the rough cost of fixing PROGRAM
    alankar ask-ai fix PROVIDER MODEL PROGRAM EXPECTED OUTPUT ANSWER [--no-run]
                                                            Fix with AI (alankar/ai/fixer.py); the program to ANSWER
    alankar ask-ai game-picture PROGRAM PICTURE             a hidden 10-second test run of a game; its last frame
                                                            saved to PICTURE (a PNG), for "Include what the game showed"

estimate, write, fix-estimate and fix also take --pictures LIST: the pictures Studio added (alankar/ai/pictures.py:
a UTF-8 file, one line each, a PNG's path, a tab, what it is). With pictures, a model that can't see them is never
asked: estimate and fix-estimate say so, and which can, with exit code 5.

REQUEST and EXPECTED are UTF-8 files with what the person typed (EXPECTED: what the program should do; it may be
empty); OUTPUT is what Studio's output panel showed when the program last ran. Fix test-runs each try for 10 seconds
(a game hidden: alankar/tools/probe.py), unless --no-run, as Studio's Fix with AI says before Send; exit codes as
write's (2: the best try, which is better than the program but still has problems), 3: nothing to fix (the AI
wasn't asked), and 4: no try was better than the program as it was (nothing is written). The key, for a provider that needs one, is read from Windows
Credential Manager (alankar/ai/keys.py): it is never a parameter, never printed and never written anywhere. The
program written is only text in the editor: write never runs it, and Studio runs it only when Run is pressed (fix's
test runs are said in Studio before Send, with a box to untick).

Exit codes for write: 0 a program with no mistakes; 2 a program that still has mistakes (they are listed); 1 no
program (the reason, in plain words, on the last line, after "AI: ").
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..ai import keys
from ..ai.openrouter import AIError
from ..ai.providers import ATTEMPTS, LOCAL_ATTEMPTS, PROVIDERS, chat, estimate, local_models, provider

GUIDE_SETTING = "ALANKAR_AI_GUIDE"   # "short" or "full": which guide, whatever the provider (for comparing them)


def _small(name: str) -> bool:
    """The short guide for a model on this computer, the full one for Claude and OpenRouter, unless set."""
    import os
    chosen = os.environ.get(GUIDE_SETTING, "").strip().lower()
    if chosen in ("short", "full"):
        return chosen == "short"
    return provider(name).local


def _guide(name: str, description: str) -> str:
    if _small(name):
        from ..ai.compact import compact_guide
        return compact_guide(description)
    from ..ai.writer import system_prompt
    return system_prompt()


BLIND = 5   # (exit code: pictures were added, and the chosen model can't see them)
NOT_A_GAME = 6   # (game-picture: the program opened no game window, so there is no picture of it)


def _pictures(argv: list[str]) -> tuple[list[str], list]:
    """--pictures LIST taken out of the words, and the pictures it lists."""
    from ..ai.pictures import read_list
    if "--pictures" not in argv:
        return argv, []
    at = argv.index("--pictures")
    if at + 1 >= len(argv):
        raise AIError("--pictures needs the file that lists them.")
    return argv[:at] + argv[at + 2:], read_list(argv[at + 1])


def _seen(name: str, model: str, pictures: list) -> None:
    """With pictures, the model must see them: if it can't, the person is told (and which can), nothing is sent."""
    from ..ai.pictures import can_see
    if pictures:
        sees, why = can_see(name, model)
        if not sees:
            raise _Blind(why)


class _Blind(AIError):
    pass


def main(argv: list[str], say=print) -> int:
    try:
        argv = [word.strip() for word in argv]   # (a model typed or pasted in AI settings may carry spaces)
        argv, pictures = _pictures(argv)
        what = argv[0] if argv else ""
        if what == "game-picture" and len(argv) == 3 and not pictures:
            return _game_picture(Path(argv[1]), Path(argv[2]), say)
        if what in ("estimate", "write", "fix-estimate", "fix") and len(argv) > 2:
            _seen(argv[1], argv[2], pictures)
        if what == "models" and len(argv) == 2:
            chosen = provider(argv[1])
            found = local_models(argv[1])
            if chosen.default:
                found = [chosen.default] + [m for m in found if m != chosen.default]
            for model in found:
                say(model)
            return 0
        if what == "estimate" and len(argv) == 4:
            request = Path(argv[3]).read_text(encoding="utf-8")
            say(json.dumps(estimate(argv[1], argv[2], request, len(_guide(argv[1], request)), pictures)))
            return 0
        if what == "write" and len(argv) == 5:
            return _write(argv[1], argv[2], Path(argv[3]).read_text(encoding="utf-8").strip(), Path(argv[4]), say,
                          pictures)
        if what == "fix-estimate" and len(argv) in (6, 7) and argv[6:] in ([], ["--no-run"]):
            return _fix_estimate(*argv[1:6], not argv[6:], say, pictures)
        if what == "fix" and len(argv) in (7, 8) and argv[7:] in ([], ["--no-run"]):
            return _fix(*argv[1:7], not argv[7:], say, pictures)
        say("Usage: alankar ask-ai models PROVIDER | estimate PROVIDER MODEL REQUEST | "
            "write PROVIDER MODEL REQUEST PROGRAM | fix-estimate PROVIDER MODEL PROGRAM EXPECTED OUTPUT [--no-run] | "
            "fix PROVIDER MODEL PROGRAM EXPECTED OUTPUT ANSWER [--no-run] | game-picture PROGRAM PICTURE   "
            "(estimate, write and fix also take --pictures LIST; providers: " + ", ".join(PROVIDERS) + ")")
        return 1
    except _Blind as problem:
        say(f"AI: {problem}")
        return BLIND
    except AIError as problem:
        say(f"AI: {problem}")
        return 1
    except OSError as problem:
        say(f"AI: a file couldn't be read or written ({problem.strerror or problem}).")
        return 1


def _key(chosen, name: str) -> str | None:
    """The person's key from Credential Manager, for a provider that needs one (never printed or written)."""
    if not chosen.needs_key:
        return None
    if not keys.available():
        raise AIError(f"{chosen.name} needs your key, and there is no key store on this system yet. Choose a "
                      "local model (Ollama or LM Studio).")
    key = keys.read(name)
    if not key:
        raise AIError(f"No key is saved for {chosen.name}. Open AI > AI settings, paste your key and press "
                      "Save key.")
    return key


def _game_picture(program: Path, picture: Path, say) -> int:
    """A hidden test run of the game, as Fix with AI's (probe.py), its last frame saved as a PNG for Studio to
    show (and, only if Send is pressed, send)."""
    from ..ai.fixer import RUN_SECONDS
    from ..tools.probe import probe
    if not program.is_file():
        raise AIError("Save the program first: the game is test-run from its file.")
    picture.unlink(missing_ok=True)
    said = probe(program, RUN_SECONDS, screenshot=picture)
    if not said.built:
        raise AIError("The program has mistakes, so it couldn't be test-run for a picture: " + said.summary())
    if not said.game or not picture.is_file():
        picture.unlink(missing_ok=True)
        say("AI: This program doesn't open a game window, so there's no picture of what it showed: what it showed "
            "in the output panel goes with the request anyway.")
        return NOT_A_GAME
    say(said.summary())
    return 0


def _write(name: str, model: str, description: str, program: Path, say, pictures: list | None = None) -> int:
    from ..ai.writer import write_program
    chosen = provider(name)
    key = _key(chosen, name)
    if not model:
        raise AIError("Choose a model in AI > AI settings first.")
    if not description:
        raise AIError("Describe the program you want first, for example: a times table for 7.")
    small = _small(name)
    if pictures:
        from ..ai.pictures import said as how_many
        say(f"With {how_many(pictures)}: " + ", ".join(p.label for p in pictures) + ".")
    result = write_program(description, attempts=LOCAL_ATTEMPTS if chosen.local else ATTEMPTS, model=model,
                           ask=lambda messages: chat(name, model, messages, key),
                           progress=lambda message: say(message.replace("the AI", chosen.name)),
                           small_model=small, pictures=pictures)
    program.write_text(result.program, encoding="utf-8")
    lines = result.program.count("\n")
    if result.clean:
        say(f"{chosen.name} wrote {lines} line{'s' if lines != 1 else ''}, and the checker found no mistakes.")
        return 0
    say(f"{chosen.name} wrote {lines} line{'s' if lines != 1 else ''}, but {len(result.problems)} mistake"
        f"{'s are' if len(result.problems) != 1 else ' is'} left after {result.attempts} tries:")
    for problem in result.problems:
        say(problem)
    return 2


def _fix_parts(program_path: str, expected_path: str, output_path: str) -> tuple[Path, str, str, str]:
    """The program (its saved file), what the person expects, and what Studio showed when it last ran."""
    from ..compiler import read_source
    program = Path(program_path).resolve()
    if not program.is_file():
        raise AIError("Save the program first: Fix with AI needs to know its folder, for the files it uses.")
    expected = Path(expected_path).read_text(encoding="utf-8").strip() if expected_path else ""
    output = Path(output_path).read_text(encoding="utf-8") if output_path and Path(output_path).is_file() else ""
    return program, read_source(program), expected, output


def _fix_estimate(name: str, model: str, program_path: str, expected_path: str, output_path: str, test_run: bool,
                  say, pictures: list | None = None) -> int:
    from ..ai.fixer import fix_request, project_files
    program, source, expected, output = _fix_parts(program_path, expected_path, output_path)
    request = fix_request(source, program.name, expected, [], output, project_files(program.parent))
    found = estimate(name, model, request, len(_guide(name, expected + "\n" + source)), pictures)
    found["text"] += (" Each try is checked, then test-run for 10 seconds (a game hidden) before the next;"
                      if test_run else " Each try is checked, and not run;") + (
        " nothing is saved, and Ctrl+Z puts back what was there.")
    say(json.dumps(found))
    return 0


def _fix(name: str, model: str, program_path: str, expected_path: str, output_path: str, result_path: str,
         test_run: bool, say, pictures: list | None = None) -> int:
    from ..ai.fixer import fix_program
    chosen = provider(name)
    key = _key(chosen, name)
    if not model:
        raise AIError("Choose a model in AI > AI settings first.")
    program, source, expected, output = _fix_parts(program_path, expected_path, output_path)
    small = _small(name)
    if pictures:
        from ..ai.pictures import said as how_many
        say(f"With {how_many(pictures)}: " + ", ".join(p.label for p in pictures) + ".")
    result = fix_program(program, source, expected, output, attempts=LOCAL_ATTEMPTS if chosen.local else ATTEMPTS,
                         ask=lambda messages: chat(name, model, messages, key),
                         progress=lambda message: say(message.replace("the AI", chosen.name)),
                         small_model=small, test_run=test_run,
                         guide=None if small else _guide(name, expected + "\n" + source), pictures=pictures)
    if not result.asked:
        say("Nothing to fix: the checker finds no mistakes" + (" and it runs for 10 seconds without a problem"
                                                                if test_run else "")
            + ". Say what it should do differently, and ask again.")
        return 3
    tries = len(result.tries)
    if not result.improved:   # (no try was better: nothing is written, and the program stays as it was)
        say(f"None of the {tries} tries was better than the program as it was, so it is left as it was. Still "
            "wrong:")
        for problem in result.problems:
            say(problem)
        return 4
    Path(result_path).write_text(result.program, encoding="utf-8")
    if result.without_ai:
        say("Fixed with Alankar's own suggestions: no mistakes" + (", and it runs for 10 seconds without a problem"
                                                                   if test_run else "")
            + f". {chosen.name} wasn't needed.")
        return 0
    if result.clean and result.ran:
        say(f"{chosen.name} fixed it in {tries} tr{'ies' if tries != 1 else 'y'}: no mistakes"
            + (", and it runs for 10 seconds without a problem." if test_run else "."))
        return 0
    say(f"After {tries} tries, the best one still has these problems:")
    for problem in result.problems:
        say(problem)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

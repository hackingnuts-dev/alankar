"""'alankar ask-ai': what Alankar Studio's Ask AI runs (studio/windows/ask_ai.c). Studio starts it only when Ask AI
is turned on and the person asks; nothing here runs, or sends anything, otherwise.

    alankar ask-ai models PROVIDER                          the models to choose from (one per line, the default first)
    alankar ask-ai estimate PROVIDER MODEL REQUEST          the rough cost, before anything is sent (one line of JSON)
    alankar ask-ai write PROVIDER MODEL REQUEST PROGRAM     ask, check, fix; the program written to PROGRAM

REQUEST is a UTF-8 file with what the person typed. The key, for a provider that needs one, is read from Windows
Credential Manager (alankar/ai/keys.py): it is never a parameter, never printed and never written anywhere. The
program written is only text in the editor: it never runs here, and Studio runs it only when Run is pressed.

Exit codes for write: 0 a program with no mistakes; 2 a program that still has mistakes (they are listed); 1 no
program (the reason, in plain words, on the last line, after "AI: ").
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..ai import keys
from ..ai.openrouter import AIError
from ..ai.providers import ATTEMPTS, PROVIDERS, chat, estimate, local_models, provider


def main(argv: list[str], say=print) -> int:
    try:
        argv = [word.strip() for word in argv]   # (a model typed or pasted in AI settings may carry spaces)
        what = argv[0] if argv else ""
        if what == "models" and len(argv) == 2:
            chosen = provider(argv[1])
            found = local_models(argv[1])
            if chosen.default:
                found = [chosen.default] + [m for m in found if m != chosen.default]
            for model in found:
                say(model)
            return 0
        if what == "estimate" and len(argv) == 4:
            from ..ai.writer import system_prompt
            request = Path(argv[3]).read_text(encoding="utf-8")
            say(json.dumps(estimate(argv[1], argv[2], request, len(system_prompt()))))
            return 0
        if what == "write" and len(argv) == 5:
            return _write(argv[1], argv[2], Path(argv[3]).read_text(encoding="utf-8").strip(), Path(argv[4]), say)
        say("Usage: alankar ask-ai models PROVIDER | estimate PROVIDER MODEL REQUEST | "
            "write PROVIDER MODEL REQUEST PROGRAM   (providers: " + ", ".join(PROVIDERS) + ")")
        return 1
    except AIError as problem:
        say(f"AI: {problem}")
        return 1
    except OSError as problem:
        say(f"AI: a file couldn't be read or written ({problem.strerror or problem}).")
        return 1


def _write(name: str, model: str, description: str, program: Path, say) -> int:
    from ..ai.writer import write_program
    chosen = provider(name)
    key = None
    if chosen.needs_key:
        if not keys.available():
            raise AIError(f"{chosen.name} needs your key, and there is no key store on this system yet. Choose a "
                          "local model (Ollama or LM Studio).")
        key = keys.read(name)
        if not key:
            raise AIError(f"No key is saved for {chosen.name}. Open AI > AI settings, paste your key and press "
                          "Save key.")
    if not model:
        raise AIError("Choose a model in AI > AI settings first.")
    if not description:
        raise AIError("Describe the program you want first, for example: a times table for 7.")
    result = write_program(description, attempts=ATTEMPTS, model=model,
                           ask=lambda messages: chat(name, model, messages, key),
                           progress=lambda message: say(message.replace("the AI", chosen.name)))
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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

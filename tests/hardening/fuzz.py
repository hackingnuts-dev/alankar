"""Fuzzing the reader and the checker: random and broken programs must never crash the compiler, and every
mistake must be explained in plain English.

    python tests/hardening/fuzz.py --cases 20000 --seed 1      (prints every crash and every odd message)

Inputs: random text, and mutations of every program in the repository (lines deleted, duplicated or swapped,
words deleted, swapped or put in, indentation changed, punctuation and letters from other languages put in,
lines cut short), plus very long and deeply nested programs. For each one:
  * analyse() (the reader and checker, finding every mistake) must give back mistakes, never raise anything
    else;
  * check_source() must either accept the program or raise an AlankarError;
  * each mistake's message must read as English: not empty, no Python leaking through ("None", "object at",
    "Traceback", braces);
  * a program the checker accepts must also translate, and become LLVM IR, without crashing.
"""

from __future__ import annotations

import argparse
import random
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

WORDS = ["show", "is", "if", "otherwise", "to", "a", "the", "of", "list", "item", "for", "each", "in", "from",
         "do", "this", "times", "while", "repeat", "forever", "stop", "skip", "give", "back", "each", "plus",
         "minus", "divided", "by", "joined", "with", "and", "or", "not", "yes", "no", "nothing", "add", "end",
         "change", "set", "ask", "use", "teach", "fail", "try", "that", "fails", "depending", "on", "when", "it",
         "record", "remember", "every", "whose", "sorted", "channel", "send", "start", "meanwhile", "pause", "here",
         "freeze", "run", "these", "machine", "instructions", "building", "windows", "pin", "13", "0", "minus",
         "1.5", '"text"', '""', "x", "total", "names", "planets's", "'s", "(", ")", ",", ":", ";", "नमस्ते",
         "Ünï", "😀", "9223372036854775808", "1_000", "0.0000001", "ff", "hexadecimal", "a person with name"]
ODD = ["\t", "  ", " ", "​", '"', "“", "”", "'", "’", "+", "-", "*", "/", "{", "}", "[", "]", "#",
       "@", "%", "\\", "\x00", "\r", "é", "中", "퟿", "؟", "�"]


def corpus() -> list[str]:
    found = []
    for path in sorted(ROOT.glob("tests/**/*.alk")) + sorted(ROOT.glob("bench/*.alk")):
        try:
            found.append(path.read_text(encoding="utf-8-sig"))
        except UnicodeDecodeError:
            pass
    return found


def mutate(rng: random.Random, source: str) -> str:
    lines = source.splitlines() or [""]
    for _ in range(rng.randint(1, 4)):
        what = rng.randint(0, 11)
        i = rng.randrange(len(lines))
        words = lines[i].split(" ")
        if what == 0 and len(lines) > 1:
            del lines[i]
        elif what == 1:
            lines.insert(i, lines[rng.randrange(len(lines))])
        elif what == 2 and len(lines) > 1:
            j = rng.randrange(len(lines))
            lines[i], lines[j] = lines[j], lines[i]
        elif what == 3 and len(words) > 1:
            del words[rng.randrange(len(words))]
            lines[i] = " ".join(words)
        elif what == 4 and len(words) > 1:
            a, b = rng.randrange(len(words)), rng.randrange(len(words))
            words[a], words[b] = words[b], words[a]
            lines[i] = " ".join(words)
        elif what == 5:
            words.insert(rng.randint(0, len(words)), rng.choice(WORDS))
            lines[i] = " ".join(words)
        elif what == 6:
            lines[i] = " " * rng.choice([0, 1, 2, 3, 4, 5, 8, 12]) + lines[i].lstrip()
        elif what == 7 and lines[i]:
            at = rng.randrange(len(lines[i]) + 1)
            lines[i] = lines[i][:at] + rng.choice(ODD) + lines[i][at:]
        elif what == 8 and lines[i]:
            lines[i] = lines[i][:rng.randrange(len(lines[i]) + 1)]
        elif what == 9:
            lines[i] = lines[i] + rng.choice([":", ",", " and", " of", " to", " is", " (", ")"])
        elif what == 10:
            lines.insert(i, " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 8))))
        else:
            words[rng.randrange(len(words))] = rng.choice(WORDS)
            lines[i] = " ".join(words)
    return "\n".join(lines) + rng.choice(["\n", "", "\n\n", "\r\n"])


def random_text(rng: random.Random) -> str:
    pieces = WORDS + ODD + ["\n", "\n    ", "\n        "]
    return " ".join(rng.choice(pieces) for _ in range(rng.randint(0, 60)))


def extreme(rng: random.Random) -> str:
    kind = rng.randint(0, 5)
    if kind == 0:  # very deep nesting
        depth = rng.randint(50, 300)
        return "".join("    " * d + "if yes:\n" for d in range(depth)) + "    " * depth + "show 1\n"
    if kind == 1:  # a very long line
        return "show " + " plus ".join(str(rng.randint(0, 9)) for _ in range(rng.randint(500, 3000))) + "\n"
    if kind == 2:  # very many lines
        return "".join(f"x{i} is {i}\nshow x{i}\n" for i in range(rng.randint(2000, 6000)))
    if kind == 3:  # deeply nested brackets
        depth = rng.randint(50, 400)
        return "show " + "(" * depth + "1" + ")" * depth + "\n"
    if kind == 4:  # a long text
        return 'show "' + "é" * rng.randint(10000, 100000) + '"\n'
    return "show " + "minus " * rng.randint(50, 500) + "1\n"


LEAKS = ["None", "object at", "Traceback", "{", "}", "<class", "Kind.", "ListKind(", "RecordKind(", "NameRef(",
         "Expr", "TokenKind"]


@dataclass
class Finding:
    source: str
    what: str


def try_one(source: str) -> list[Finding]:
    from alankar.backend import build_module
    from alankar.compiler import analyse, check_source
    from alankar.errors import AlankarError
    from alankar.translator import translate
    found = []
    try:
        analysis = analyse(source)
        problems = analysis.problems
    except RecursionError:
        return [Finding(source, "analyse: RecursionError (nested too deeply), with no plain-English message")]
    except Exception:
        return [Finding(source, "analyse crashed:\n" + traceback.format_exc(limit=6))]
    import re
    for problem in problems + analysis.warnings:
        message = str(problem)
        # what the program itself says is quoted back ('...' or "..."): only the rest is the compiler's own words
        own = re.sub(r"(?<![A-Za-z])'[^']*'(?![A-Za-z])|\"[^\"]*\"", "", " ".join((problem.what or "", problem.why or "", problem.fix or "")))
        if not problem.what or any(leak in own for leak in LEAKS):
            found.append(Finding(source, f"an odd message: {message}"))
    try:
        program = check_source(source)
    except AlankarError:
        return found
    except RecursionError:
        return found + [Finding(source, "check_source: RecursionError, with no plain-English message")]
    except Exception:
        return found + [Finding(source, "check_source crashed:\n" + traceback.format_exc(limit=6))]
    if problems:
        found.append(Finding(source, f"analyse found mistakes ({problems[0]}) but check_source accepted it"))
    try:
        build_module(translate(program))
    except AlankarError:
        pass  # (a mistake found while translating, such as one for another kind of computer: fine)
    except Exception:
        found.append(Finding(source, "translating or making IR crashed:\n" + traceback.format_exc(limit=6)))
    return found


def run(cases: int, seed: int) -> list[Finding]:
    rng = random.Random(seed)
    programs = corpus()
    found = []
    for n in range(cases):
        r = rng.random()
        source = (mutate(rng, rng.choice(programs)) if r < 0.85 else random_text(rng) if r < 0.97 else extreme(rng))
        found += try_one(source)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    found = run(args.cases, args.seed)
    kinds: dict[str, Finding] = {}
    for f in found:
        first = f.what.strip().splitlines()[-1] if "crashed" in f.what else f.what[:120]
        kinds.setdefault(first, f)
    for what, f in list(kinds.items())[:25]:
        print("=" * 70)
        print(f.what.strip())
        print("--- the program ---")
        print(f.source[:1500])
    print(f"{args.cases} programs tried: {len(found)} findings, {len(kinds)} different kinds.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

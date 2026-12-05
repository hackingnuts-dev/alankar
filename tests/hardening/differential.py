"""Differential testing: random small Alankar programs, each with a Python twin; both run, outputs compared.

    python tests/hardening/differential.py --programs 2000 --seed 1     (prints every mismatch)

Each program uses whole numbers, decimals, text, yes or no, lists, ifs, loops and taught sentences. Its Python
twin follows Alankar's rules exactly: 'the remainder of a divided by b' has the sign of a (as in C), decimals
are shown with up to 15 significant digits, yes or no as yes/no, lists as "1, 2, 3" ("an empty list" when
empty), and 'in capitals' changes only a to z. The programs use strict mode, so whole numbers that overflow
stop the program (the twin keeps numbers small, and leaves out any program whose numbers grow too big) and
decimals are rounded step by step, exactly as Python does.

Many programs are put into one Alankar file (each with names of its own, and a line marking where it starts),
so thousands can be checked with a few dozen builds.
"""

from __future__ import annotations

import argparse
import random
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

LIMIT = 2 ** 40  # the twin leaves out programs whose whole numbers grow past this
MARK = "=== program "


class TooBig(Exception):
    pass


# --- what the Python twin uses -----------------------------------------------------------------------

def W(n):
    """A whole number result: too big ones leave the program out."""
    if isinstance(n, bool) or not isinstance(n, int):
        return n
    if abs(n) > LIMIT:
        raise TooBig
    return n


def rem(a, b):
    """'the remainder of a divided by b': the sign of a, as in C (and Alankar)."""
    if isinstance(a, float) or isinstance(b, float):
        import math
        return math.fmod(a, b)
    r = abs(a) % abs(b)
    return W(r if a >= 0 else -r)


def text_of(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v + 0.0:.15g}"  # (minus zero is written 0)
    if isinstance(v, list):
        return ", ".join(text_of(x) for x in v) if v else "an empty list"
    return str(v)


def whole_part(a, b):
    """'the whole part of a divided by b': toward zero, as in C."""
    q = abs(a) // abs(b)
    return W(q if (a >= 0) == (b >= 0) else -q)


def rounded(x):
    """'x rounded': the nearest whole number, halves away from zero."""
    import math
    return W(int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1))


def power(a, b):
    return W(a ** b)


def places(x, n):
    """'x with n decimal places': the number as written (15 significant digits) rounded, halves away from zero, as
    'rounded' does; minus zero is written 0."""
    import decimal
    x = float(x)
    if abs(x * 10 ** n) < 1e15:
        written = decimal.Decimal(format(x * 10 ** n, ".15g"))
        x = float(written.quantize(decimal.Decimal(1), rounding=decimal.ROUND_HALF_UP)) / 10 ** n
    text = format(x + 0.0, f".{n}f")
    return text[1:] if text.startswith("-") and set(text[1:]) <= set("0.") else text


def capitals(t: str) -> str:
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in t)


# --- the generator ----------------------------------------------------------------------------------

WORDS = ["cat", "Dog", "été", "नमस्ते", "a b", "", "x", "zebra", "Ünï"]


@dataclass
class Program:
    prefix: str
    rng: random.Random
    alankar: list = field(default_factory=list)
    python: list = field(default_factory=list)
    names: dict = field(default_factory=dict)  # name -> kind: whole, decimal, text, yesno, list
    taught: list = field(default_factory=list)  # (words, kind of the value given, kind given back)
    counter: int = 0

    def new_name(self) -> str:
        self.counter += 1
        return f"{self.prefix}v{self.counter}"

    def pick(self, kind):
        found = [n for n, k in self.names.items() if k == kind]
        return self.rng.choice(found) if found else None

    # expressions: (alankar text, python text)
    def whole(self, depth=0):
        r = self.rng.random()
        name = self.pick("whole")
        if depth > 2 or r < 0.3:
            n = self.rng.randint(-20, 20)
            return (f"(minus {-n})" if n < 0 else str(n)), str(n)
        if r < 0.45 and name:
            return name, name
        if r < 0.5 and self.taught and any(t[2] == "whole" for t in self.taught):
            words, given, _ = self.rng.choice([t for t in self.taught if t[2] == "whole"])
            a, p = self.whole(depth + 1)
            return f"({words} {a})", f"{words.replace(' ', '_')}({p})"
        if r < 0.55:
            a, pa = self.whole(depth + 1)
            e = self.rng.randint(0, 3)
            return f"({a} to the power of {e})", f"power({pa}, {e})"
        if r < 0.6:
            a, pa = self.whole(depth + 1)
            d = self.rng.choice([1, 2, 3, -4, 7])
            dl = f"(minus {-d})" if d < 0 else str(d)
            return f"(the whole part of {a} divided by {dl})", f"whole_part({pa}, {d})"
        if r < 0.64:
            a, pa = self.decimal(depth + 1)
            return f"({a} rounded)", f"rounded({pa})"
        lists = [n for n, k in self.names.items() if k == "list whole"]
        if r < 0.72 and lists:
            name = self.rng.choice(lists)
            return f"(the length of {name})", f"len({name})"
        records = [n for n, k in self.names.items() if k == "record"]
        if r < 0.76 and records:
            name = self.rng.choice(records)
            return f"{name}'s size", f"{name}['size']"
        a, pa = self.whole(depth + 1)
        b, pb = self.whole(depth + 1)
        op = self.rng.choice(["plus", "minus", "times", "remainder"])
        if op == "remainder":
            d = self.rng.choice([1, 2, 3, 7, -3, 10])
            dl = f"(minus {-d})" if d < 0 else str(d)
            return f"(the remainder of {a} divided by {dl})", f"rem({pa}, {d})"
        py = {"plus": "+", "minus": "-", "times": "*"}[op]
        return f"({a} {op} {b})", f"W({pa} {py} {pb})"

    def decimal(self, depth=0):
        r = self.rng.random()
        name = self.pick("decimal")
        if depth > 2 or r < 0.3:
            x = self.rng.choice([0.5, 1.25, 2.5, 0.1, 0.2, 3.75, 10.0, 0.0, 1e-3])
            if self.rng.random() < 0.3:
                return f"(minus {x!r})", f"(-{x!r})"
            return repr(x), repr(x)
        if r < 0.45 and name:
            return name, name
        if r < 0.55:
            a, pa = self.whole(depth + 1)
            d = self.rng.choice([2, 4, 5, 8, 3])
            return f"({a} divided by {d})", f"({pa} / {d})"
        if r < 0.58:
            n = self.rng.choice(["13", "-2.5", "0", "1e3", "  7 "])
            return f'(the number in "{n}")', f"float({n.strip()!r})"
        if r < 0.6:
            a, pa = self.decimal(depth + 1)
            return f"(the square root of ({a} times {a}))", f"math.sqrt(float({pa}) * float({pa}))"
        records = [n for n, k in self.names.items() if k == "record"]
        if r < 0.65 and records:
            name = self.rng.choice(records)
            return f"{name}'s weight", f"{name}['weight']"
        a, pa = self.decimal(depth + 1)
        b, pb = (self.decimal(depth + 1) if self.rng.random() < 0.7 else self.whole(depth + 1))
        op = self.rng.choice(["plus", "minus", "times"])
        py = {"plus": "+", "minus": "-", "times": "*"}[op]
        return f"({a} {op} {b})", f"(float({pa}) {py} float({pb}))"

    def text(self, depth=0):
        r = self.rng.random()
        name = self.pick("text")
        if depth > 2 or r < 0.35:
            w = self.rng.choice(WORDS)
            return f'"{w}"', repr(w)
        if r < 0.5 and name:
            return name, name
        if r < 0.65:
            a, pa = self.text(depth + 1)
            return f"({a} in capitals)", f"capitals({pa})"
        if r < 0.7:
            a, pa = self.decimal(depth + 1)
            places = self.rng.randint(0, 3)
            return f"({a} with {places} decimal places)", f"places({pa}, {places})"
        a, pa = self.text(depth + 1)
        kind = self.rng.choice(["text", "whole", "decimal", "yesno"])
        b, pb = getattr(self, kind)(depth + 1)
        return f"({a} joined with {b})", f"({pa} + text_of({pb}))"

    def yesno(self, depth=0):
        r = self.rng.random()
        if depth > 2 or r < 0.2:
            v = self.rng.choice([True, False])
            return ("yes" if v else "no"), str(v)
        if r < 0.65:
            kind = self.rng.choice(["whole", "decimal"])
            a, pa = getattr(self, kind)(depth + 1)
            b, pb = getattr(self, self.rng.choice(["whole", "decimal"]))(depth + 1)
            op, py = self.rng.choice([("is more than", ">"), ("is less than", "<"), ("is at least", ">="),
                                      ("is at most", "<="), ("is", "=="), ("is not", "!=")])
            return f"({a} {op} {b})", f"({pa} {py} {pb})"
        if r < 0.75:
            a, pa = self.text(depth + 1)
            b, pb = self.text(depth + 1)
            return f"({a} is {b})", f"({pa} == {pb})"
        if r < 0.85:
            a, pa = self.yesno(depth + 1)
            return f"(not {a})", f"(not {pa})"
        a, pa = self.yesno(depth + 1)
        b, pb = self.yesno(depth + 1)
        op = self.rng.choice(["and", "or"])
        return f"({a} {op} {b})", f"({pa} {op} {pb})"

    # sentences
    def line(self, a, p, depth):
        self.alankar.append("    " * depth + a)
        self.python.append("    " * depth + p)

    def statement(self, depth):
        r = self.rng.random()
        kinds = ["whole", "decimal", "text", "yesno"]
        if r < 0.3:  # a new name, or a new value for one of the same kind
            kind = self.rng.choice(kinds)
            existing = self.pick(kind) if self.rng.random() < 0.4 and depth == 0 else None
            name = existing or self.new_name()
            a, p = getattr(self, kind)()
            if kind == "decimal":
                p = f"float({p})"
            self.line(f"{name} is {a}", f"{name} = {p}", depth)
            if depth == 0:  # names first given inside an if or a loop may have no value after it
                self.names[name] = kind
        elif r < 0.55:
            kind = self.rng.choice(kinds)
            a, p = getattr(self, kind)()
            self.line(f"show {a}", f"show({p})", depth)
        elif r < 0.65 and depth < 2:
            c, pc = self.yesno()
            self.line(f"if {c}:", f"if {pc}:", depth)
            self.block(depth + 1)
            if self.rng.random() < 0.5:
                self.line("otherwise:", "else:", depth)
                self.block(depth + 1)
        elif r < 0.73 and depth < 2:
            n = self.rng.randint(0, 3)
            self.line(f"do this {n} times:", f"for _ in range({n}):", depth)
            self.block(depth + 1)
        elif r < 0.81 and depth < 2:
            a, b = self.rng.randint(-2, 3), self.rng.randint(-2, 4)
            counter = self.new_name()
            down = self.rng.random() < 0.3
            if down:
                self.line(f"for each {counter} from {a} down to {b}:".replace("from -", "from minus ")
                          .replace("to -", "to minus "), f"for {counter} in range({a}, {b} - 1, -1):", depth)
            else:
                self.line(f"for each {counter} from {a} to {b}:".replace("from -", "from minus ")
                          .replace("to -", "to minus "), f"for {counter} in range({a}, {b} + 1):", depth)
            self.names[counter] = "whole"
            self.block(depth + 1)
            del self.names[counter]
        elif r < 0.9 and depth == 0:
            name = self.new_name()
            kind = self.rng.choice(["whole", "decimal", "text"])
            items = [getattr(self, kind)(2) for _ in range(self.rng.randint(0, 4))]
            if items:
                self.line(f"{name} is a list of {', '.join(a for a, _ in items)}",
                          f"{name} = [{', '.join((f'float({p})' if kind == 'decimal' else p) for _, p in items)}]",
                          depth)
            else:
                self.line(f"{name} is an empty list", f"{name} = []", depth)
                kind = "whole"
            if kind != "text" and items:
                self.line(f"show {name} sorted", f"show(sorted({name}))", depth)
                self.line(f"show the sum of {name}", f"show(lsum({name}, {kind == 'decimal'}))", depth)
            self.line(f"show the length of {name}", f"show(len({name}))", depth)
            self.line(f"show {name}", f"show({name})", depth)
            if items:
                each = self.new_name()
                self.line(f"for each {each} in {name}:", f"for {each} in {name}:", depth)
                self.names[each] = kind
                self.block(depth + 1)
                del self.names[each]
        elif r < 0.93 and depth == 0:
            self.more(depth)
        else:
            a, p = self.text()
            self.line(f"show the length of {a}", f"show(len({p}))", depth)

    def more(self, depth):
        """Lists that grow, items of lists, records, while with stop and skip, depending on."""
        choice = self.rng.randint(0, 3)
        if choice == 0:
            name, counter = self.new_name(), self.new_name()
            self.line(f"{name} is an empty list", f"{name} = []", depth)
            n = self.rng.randint(0, 6)
            self.line(f"for each {counter} from 1 to {n}:", f"for {counter} in range(1, {n} + 1):", depth)
            self.names[counter] = "whole"
            a, p = self.whole(1)
            del self.names[counter]
            self.line(f"add {a} to the end of {name}", f"{name}.append({p})", depth + 1)
            self.line(f"show {name}", f"show({name})", depth)
            if n:
                k = self.rng.randint(1, n)
                self.line(f"show item {k} of {name}", f"show({name}[{k} - 1])", depth)
                v, pv = self.whole(1)
                self.line(f"change item {k} of {name} to {v}", f"{name}[{k} - 1] = {pv}", depth)
                self.line(f"show {name}", f"show({name})", depth)
            self.names[name] = "list whole"
        elif choice == 1:
            name = self.new_name()
            a, pa = self.whole(1)
            b, pb = self.decimal(1)
            self.line(f"{name} is a box with size {a} and weight {b}",
                      f"{name} = {{'size': {pa}, 'weight': float({pb})}}", depth)
            c, pc = self.whole(1)
            self.line(f"change {name}'s size to {c}", f"{name}['size'] = {pc}", depth)
            self.line(f"show {name}'s size", f"show({name}['size'])", depth)
            self.line(f"show {name}", f"show_box({name})", depth)
            self.names[name] = "record"
        elif choice == 2:
            counter, total = self.new_name(), self.new_name()
            limit, skip_at, stop_at = self.rng.randint(0, 8), self.rng.randint(0, 8), self.rng.randint(0, 9)
            self.line(f"{counter} is 0", f"{counter} = 0", depth)
            self.line(f"{total} is 0", f"{total} = 0", depth)
            self.line(f"while {counter} is less than {limit}:", f"while {counter} < {limit}:", depth)
            self.line(f"add 1 to {counter}", f"{counter} += 1", depth + 1)
            self.line(f"if {counter} is {skip_at}:", f"if {counter} == {skip_at}:", depth + 1)
            self.line("skip", "continue", depth + 2)
            self.line(f"if {counter} is {stop_at}:", f"if {counter} == {stop_at}:", depth + 1)
            self.line("stop", "break", depth + 2)
            self.line(f"add {counter} to {total}", f"{total} += {counter}", depth + 1)
            self.line(f"show {total}", f"show({total})", depth)
            self.names[total] = "whole"
        else:
            a, pa = self.whole(1)
            subject = self.new_name()
            self.line(f"{subject} is {a}", f"{subject} = {pa}", depth)
            self.line(f"depending on {subject}:", "if False: pass", depth)
            cases = self.rng.sample(range(-3, 4), self.rng.randint(1, 3))
            def case_line(alankar, python):  # Alankar's cases are moved in; Python's elif lines aren't
                self.alankar.append("    " * (depth + 1) + alankar)
                self.python.append("    " * depth + python)

            for i, case in enumerate(cases):
                written = f"minus {-case}" if case < 0 else str(case)
                case_line(f"when it is {written}:", f"elif {subject} == {case}:")
                self.line(f'show "case {case}"', f'show("case {case}")', depth + 2)
                self.python[-1] = "    " * (depth + 1) + self.python[-1].strip()
            low = self.rng.randint(-10, 0)
            case_line(f"when it is from minus {-low} to 10:" if low < 0 else f"when it is from {low} to 10:",
                      f"elif {low} <= {subject} <= 10:")
            self.line('show "in range"', 'show("in range")', depth + 2)
            self.python[-1] = "    " * (depth + 1) + self.python[-1].strip()
            case_line("otherwise:", "else:")
            self.line('show "other"', 'show("other")', depth + 2)
            self.python[-1] = "    " * (depth + 1) + self.python[-1].strip()

    def block(self, depth):
        for _ in range(self.rng.randint(1, 3)):
            self.statement(depth)

    def teach(self):
        """A taught sentence or two at the top: whole number in, whole number out."""
        for _ in range(self.rng.randint(0, 2)):
            words = f"{self.prefix}f{len(self.taught)}"
            saved = self.names
            self.names = {"number": "whole"}
            a, p = self.whole(1)
            self.names = saved
            self.alankar += [f"to {words} a number:", f"    give back {a}", ""]
            self.python += [f"def {words}(number):", f"    return {p}", ""]
            self.taught.append((words, "whole", "whole"))
        if self.rng.random() < 0.4:  # a sentence that uses itself: add up 1 to n
            words = f"{self.prefix}sum"
            self.alankar += [f"to {words} a number:", "    if number is at most 0 or number is more than 50:", "        give back 0",
                             f"    give back number plus ({words} (number minus 1))", ""]
            self.python += [f"def {words}(number):", "    if number <= 0 or number > 50:", "        return 0",
                            f"    return W(number + {words}(number - 1))", ""]
            self.taught.append((words, "whole", "whole"))


def make(seed: int, index: int) -> Program:
    program = Program(f"p{index}", random.Random(seed * 100003 + index))
    program.teach()
    program.alankar_taught = len(program.alankar)
    for _ in range(program.rng.randint(3, 9)):
        program.statement(0)
    return program


def show(value):
    print(text_of(value))


def show_box(box):
    print(f"a box with size {text_of(box['size'])} and weight {text_of(box['weight'])}")


def lsum(items, decimal):
    total = 0.0 if decimal else 0
    for x in items:
        total = W(total + x)
    return total


def python_output(program: Program) -> str | None:
    """What the Python twin shows (None: its numbers grew too big, so it is left out)."""
    import io
    from contextlib import redirect_stdout
    out = io.StringIO()
    import math
    scope = {"W": W, "rem": rem, "text_of": text_of, "capitals": capitals, "show": show, "lsum": lsum,
             "whole_part": whole_part, "rounded": rounded, "places": places, "power": power, "math": math, "show_box": show_box}
    try:
        with redirect_stdout(out):
            exec("\n".join(program.python), scope)
    except TooBig:
        return None
    return out.getvalue()


@dataclass
class Mismatch:
    program: Program
    expected: str
    got: str


def check(programs: list[Program], work: Path) -> list[Mismatch]:
    """Run some programs together in one Alankar file; every one whose output differs from its twin's."""
    from alankar.compiler import build
    from alankar.errors import AlankarError
    wanted = {}
    lines = ["use strict mode"]
    for program in programs:
        expected = python_output(program)
        if expected is None:
            continue
        wanted[program.prefix] = (program, expected)
    for prefix, (program, _) in wanted.items():  # taught sentences first, at the top
        lines += program.alankar[:program.alankar_taught]
    for prefix, (program, _) in wanted.items():
        lines.append(f'show "{MARK}{prefix}"')
        lines += program.alankar[program.alankar_taught:]
    source = "\n".join(lines) + "\n"
    try:
        exe = build(source, work / "differential.exe").exe
    except AlankarError as mistake:
        return refused(list(wanted.values())) or [
            Mismatch(program, expected, f"(the compiler refused them together, but none on its own: {mistake})")
            for program, expected in wanted.values()][:1]
    done = subprocess.run([str(exe)], capture_output=True, timeout=120)
    shown = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    parts = {}
    for chunk in shown.split(MARK)[1:]:
        prefix, _, rest = chunk.partition("\n")
        parts[prefix] = rest
    found = []
    for prefix, (program, expected) in wanted.items():
        got = parts.get(prefix, "(not reached: " + done.stderr.decode("utf-8", "replace").strip() + ")")
        if got != expected:
            found.append(Mismatch(program, expected, got))
    return found


def refused(wanted: list[tuple[Program, str]]) -> list[Mismatch]:
    """Every program the compiler refuses on its own (when it refused a group of them: which ones it was)."""
    from alankar.compiler import check_source
    from alankar.errors import AlankarError
    found = []
    for program, expected in wanted:
        try:
            check_source("use strict mode\n" + "\n".join(program.alankar) + "\n")
        except AlankarError as mistake:
            found.append(Mismatch(program, expected, f"(the compiler refused it: {mistake})"))
    return found


def run(programs: int, seed: int, per_build: int = 25) -> tuple[int, list[Mismatch]]:
    made = [make(seed, i) for i in range(programs)]
    found = []
    checked = 0
    from alankar.workfolders import work_folder
    with work_folder("alankar-differential-") as folder:
        for start in range(0, len(made), per_build):
            group = made[start:start + per_build]
            checked += sum(1 for p in group if python_output(p) is not None)
            found += check(group, Path(folder))
    return checked, found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--programs", type=int, default=500)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    checked, found = run(args.programs, args.seed)
    for mismatch in found[:10]:
        print("=" * 70)
        print(f"(program {mismatch.program.prefix} of seed {args.seed})")
        print("\n".join(mismatch.program.alankar))
        print("--- expected (Python) ---")
        print(mismatch.expected)
        print("--- Alankar showed ---")
        print(mismatch.got)
    print(f"{checked} programs checked, {len(found)} different (seed {args.seed}).")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

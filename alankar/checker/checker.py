"""Checker: works out the kind of every value and catches mistakes before building.

This is the only stage that knows about kinds (and, later, units and strict
mode), so every type rule lives here. It fills in `kind` on each value in
the tree and returns the same tree, now checked.

Two kinds are worked out from how the whole program uses a name, so the
Checker may read the program more than once (each read learns something,
and it stops as soon as a read learns nothing new):

  * A name that is ever given a decimal number holds decimal numbers for
    its whole life, even if it starts as a whole number: 'total is 10'
    then 'divide total by 4' makes total a decimal number from the start.
  * An answer from 'ask' is text, unless the program does maths with it;
    then it is a (decimal) number, and the program asks until one is typed.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from ..errors import AlankarError, Fix
from ..kinds import WHOLE_MAX, WHOLE_MIN, Kind
from ..reader.tree import (Ask, BinaryOp, Compare, Expr, If, Logic, NothingLiteral, Repeat, Skip, Stop, While, NameRef, Negate, Not, NumberLiteral, Program, Sentence,
                           Set, Show, TextLiteral, YesNoLiteral)

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)


@dataclass(frozen=True)
class NameInfo:
    name: str
    kind: Kind
    line: int  # where it was first given a value


def check(program: Program) -> Program:
    Checker().check_program(program)
    return program


class _Learned(Exception):
    """This read of the program learned a new fact about a name; read it again."""


class Checker:
    def __init__(self) -> None:
        self.names: dict[str, NameInfo] = {}  # every name given a value so far
        self.decimal_names: set[str] = set()  # names that must hold decimal numbers
        self.number_answers: set[str] = set() # asked-for names the program does maths with
        self._asked: set[str] = set()         # names whose value (so far) came from 'ask'
        self.given: set[str] = set()          # names certain to have a value at this point
        self.loops = 0                        # how many loops the current step is inside
        self.maybe: set[str] = set()          # names that may hold nothing (learned)
        self.nothing_kinds: dict[str, Kind] = {}  # the kind of a name first given nothing (learned)
        self.something: set[str] = set()      # names in `maybe` known to hold a value at this point
        self._nothing_lines: dict[str, int] = {}
        self._guessed: set[str] = set()       # names whose kind is still a guess this read
        self._found: list[AlankarError] = []

    def check_program(self, program: Program, problems: list[AlankarError] | None = None) -> None:
        """Without `problems`, stop at the first mistake; with it, collect them all."""
        while True:
            self.names, self._asked, self.given, self.loops = {}, set(), set(), 0
            self.something, self._guessed = set(), set()
            found = self._found = []
            try:
                self.check_steps(program.sentences)
            except _Learned:
                continue
            program.maybe_nothing = set(self.maybe)
            if problems is None and found:
                raise found[0]
            if problems is not None:
                problems.extend(found)
            return

    def _learn(self, facts: set[str], name: str) -> None:
        facts.add(name)
        raise _Learned

    # --- Sentences ------------------------------------------------------------

    def check_steps(self, sentences: list[Sentence]) -> None:
        for sentence in sentences:
            try:
                self.check_sentence(sentence)
            except AlankarError as mistake:
                self._found.append(mistake)  # a later line may still teach us something

    def check_sentence(self, sentence: Sentence) -> None:
        match sentence:
            case Show(value=value):
                self.kind_of(value, may_be_nothing=True)
            case Set(name=name, value=NothingLiteral() as value, line=line):
                value.kind = Kind.NOTHING
                if name not in self.maybe:
                    self._learn(self.maybe, name)
                self._nothing_lines.setdefault(name, line.number)
                known = self.names.get(name)
                if known is None:
                    self._guessed.add(name)
                self.give(name, known.kind if known else self.nothing_kinds.get(name, Kind.TEXT), line, value.span)
                self.something.discard(name)
                self._asked.discard(name)
                sentence.kind = self.names[name].kind
            case Set(name=name, value=value, line=line):
                kind = self.kind_of(value, may_be_nothing=True)
                copied = value.name if isinstance(value, NameRef) and value.name in self.maybe else None
                if copied and copied not in self.something:  # 'b is a', where a may be nothing
                    if name not in self.maybe:
                        self._learn(self.maybe, name)
                    self._nothing_lines.setdefault(name, self._nothing_lines.get(copied, line.number))
                    self.something.discard(name)
                else:
                    self.something.add(name)
                self.give(name, kind, line, value.span)
                self._asked.discard(name)
                sentence.kind = self.names[name].kind
            case Ask(names=names, question=question, line=line):
                if question is not None and self.kind_of(question) is not Kind.TEXT:
                    raise AlankarError(
                        "The question to ask must be text.",
                        at=line, why=f"'{line.text_at(question.span)}' is a {question.kind}.",
                        fix='Put the question in double quotes, for example: ask "How old are you?" and call it age.',
                        span=question.span,
                    )
                sentence.kinds = []
                for name, span in names:
                    known = self.names.get(name)
                    wants_number = name in self.number_answers or (known is not None and known.kind in NUMBERS)
                    self.give(name, Kind.DECIMAL if wants_number else Kind.TEXT, line, span)
                    self._asked.add(name)
                    self.something.add(name)
                    sentence.kinds.append(self.names[name].kind)
            case If(condition=condition, body=body, otherwise=otherwise):
                self.condition(condition, "if")
                before, before_something = set(self.given), set(self.something)
                when_yes, when_no = _checked_for_nothing(condition)
                self.something = before_something | when_yes
                self.check_steps(body)
                given_if_yes, self.given = self.given, set(before)
                something_if_yes, self.something = self.something, before_something | when_no
                self.check_steps(otherwise or [])
                # After the if, a name is certain to have a value only if both ways gave it one.
                self.given = before | (given_if_yes & self.given)
                self.something = something_if_yes & self.something
            case Repeat(count=count, line=line):
                kind = self.kind_of(count)
                if kind not in NUMBERS:
                    if isinstance(count, NameRef) and count.name in self._asked:
                        self._learn(self.number_answers, count.name)
                    raise AlankarError(
                        f"I can't do something '{line.text_at(count.span)}' times.", at=line,
                        why=f"'{line.text_at(count.span)}' is {a(kind)}, and the number of times must be a whole number.",
                        fix="Use a whole number, for example 'do this 3 times:'.", span=count.span,
                    )
                self.loop(sentence.body)
            case While(condition=condition, body=body):
                self.condition(condition, "while")
                self.loop(body)
            case Stop(line=line) | Skip(line=line) if not self.loops:
                word = "stop" if isinstance(sentence, Stop) else "skip"
                raise AlankarError(
                    f"'{word}' is only used inside a loop, and this line isn't inside one.", at=line,
                    why=("'stop' leaves a loop early." if word == "stop" else
                         "'skip' goes on to the next time round a loop."),
                    fix="Move it into the steps of a 'do this ... times', 'repeat', 'while' or 'for each' loop.",
                )
            case Stop() | Skip():
                pass
            case _:
                raise TypeError(f"Checker has no rule for {type(sentence).__name__}")

    def loop(self, body: list[Sentence]) -> None:
        """A loop's steps may run any number of times, even none: names first given a value inside
        them aren't certain to have one after the loop."""
        before = set(self.given)
        # A later time round may start after a step that gave a name nothing.
        given_nothing = _given_nothing_in(body)
        for name, number in given_nothing.items():
            self._nothing_lines.setdefault(name, number)
        self.something -= set(given_nothing)
        start = set(self.something)
        self.loops += 1
        try:
            self.check_steps(body)
        finally:
            self.loops -= 1
        self.given = before
        self.something &= start

    def condition(self, expr: Expr, word: str) -> None:
        """The condition of an if or a loop: yes or no."""
        self._yes_no(expr, word)

    def give(self, name: str, kind: Kind, line, span) -> None:
        """Give a name a value of this kind, keeping to 'one kind for a whole life'."""
        if kind is Kind.WHOLE and name in self.decimal_names:
            kind = Kind.DECIMAL  # a whole number is stored as a decimal in a decimal name
        known = self.names.get(name)
        self.given.add(name)
        if known is not None and name in self._guessed and known.kind is not kind:
            if not (known.kind is Kind.DECIMAL and kind is Kind.WHOLE):
                self.nothing_kinds[name] = Kind.DECIMAL if kind is Kind.WHOLE and name in self.decimal_names else kind
                raise _Learned  # the guess for a name first given nothing was wrong; read again
        if known is None:
            self.names[name] = NameInfo(name, kind, line.number)
        elif known.kind is kind or (known.kind is Kind.DECIMAL and kind is Kind.WHOLE):
            pass  # same kind, or a whole number stored in a decimal name (5 becomes 5.0)
        elif known.kind is Kind.WHOLE and kind is Kind.DECIMAL:
            self._learn(self.decimal_names, name)
        else:
            raise AlankarError(
                f"I can't give '{name}' a {kind} value.",
                at=line,
                why=f"'{name}' was given a {known.kind} on line {known.line}, "
                    f"and a name keeps one kind of value for its whole life.",
                fix=f"Use a new name for the {kind}.",
                span=span,
            )

    # --- Values ---------------------------------------------------------------

    def kind_of(self, expr: Expr, may_be_nothing: bool = False) -> Kind:
        """The kind of a value. `may_be_nothing`: the value is only shown, joined or copied, so a name
        that may hold nothing is fine here; anywhere else it must be checked first."""
        match expr:
            case NothingLiteral():
                if not may_be_nothing:
                    raise AlankarError(
                        "'nothing' can't be used here.", at=expr.line,
                        why="'nothing' means there is no value, so there is nothing to work with.",
                        fix="Use 'nothing' to give a name no value ('middle_name is nothing'), or to check one "
                            "('if middle_name is nothing:').", span=expr.span,
                    )
                expr.kind = Kind.NOTHING
            case TextLiteral():
                expr.kind = Kind.TEXT
            case NumberLiteral(value=float()):
                expr.kind = Kind.DECIMAL
            case NumberLiteral(value=int() as number):
                if not WHOLE_MIN <= number <= WHOLE_MAX:
                    raise AlankarError(
                        f"The number {number} is too big.",
                        at=expr.line,
                        why=f"Whole numbers can go up to {WHOLE_MAX}.",
                        fix="Use a smaller number.",
                        span=expr.span,
                    )
                expr.kind = Kind.WHOLE
            case NameRef(name=name):
                if name not in self.names:
                    raise self._unknown_name(expr)
                if name not in self.given:
                    raise self._maybe_no_value(expr)
                if name in self.maybe and name not in self.something and not may_be_nothing:
                    raise self._maybe_nothing(expr)
                expr.kind = self.names[name].kind
            case Negate(operand=operand):
                expr.kind = self._number(operand, "minus")
            case YesNoLiteral():
                expr.kind = Kind.YES_NO
            case Not(operand=operand):
                self._yes_no(operand, "not")
                expr.kind = Kind.YES_NO
            case Logic(op=op, left=left, right=right):
                self._yes_no(left, op)
                self._yes_no(right, op, beside=left)
                expr.kind = Kind.YES_NO
            case Compare():
                self._compare(expr)
                expr.kind = Kind.YES_NO
            case BinaryOp(op="join", left=left, right=right):
                self.kind_of(left, may_be_nothing=True)
                self.kind_of(right, may_be_nothing=True)
                expr.kind = Kind.TEXT
            case BinaryOp(op=op, left=left, right=right, word=word):
                kinds = self._number(left, word), self._number(right, word)
                if op in ("divide", "remainder") and isinstance(right, NumberLiteral) and right.value == 0:
                    raise AlankarError(
                        "I can't divide by zero.",
                        at=expr.line, why="Nothing can be shared out into 0 parts.",
                        fix="Divide by a number other than 0.", span=right.span,
                    )
                if op == "divide":
                    expr.kind = Kind.DECIMAL
                elif op == "power" and isinstance(right, Negate) and kinds[1] is Kind.WHOLE and kinds[0] is Kind.WHOLE:
                    raise AlankarError(
                        "A whole number to a negative power isn't a whole number.", at=expr.line,
                        why=f"For example 2 to the power of minus 1 is 0.5.",
                        fix=f"Write the first number as a decimal, for example "
                            f"'{expr.line.text_at(left.span)}.0', if you want a decimal answer.",
                        span=expr.span,
                    )
                else:
                    expr.kind = Kind.WHOLE if kinds == (Kind.WHOLE, Kind.WHOLE) else Kind.DECIMAL
            case _:
                raise TypeError(f"Checker has no rule for {type(expr).__name__}")
        return expr.kind

    def _number(self, expr: Expr, word: str) -> Kind:
        """The kind of a value that maths is done with: it must be a number."""
        kind = self.kind_of(expr)
        if kind in NUMBERS:
            return kind
        if isinstance(expr, NameRef) and expr.name in self._asked:
            self._learn(self.number_answers, expr.name)  # the answer must be a number
        line = expr.line
        written = line.text_at(expr.span)
        fixes: list[Fix] = []
        if isinstance(expr, TextLiteral) and _looks_like_number(expr.value):
            fix = f"If you meant the number, remove the quotes: {expr.value.strip()}."
            fixes = [Fix("Remove the quotes", expr.value.strip())]
        elif word in ("plus", "add", "the sum of") or isinstance(expr, TextLiteral):
            fix = "To put text together, use 'joined with', for example: show \"Hello, \" joined with name."
        else:
            fix = "Use a number here."
        raise AlankarError(
            "I can't do maths with text.",
            at=line, why=f"'{written}' is text, and '{word}' needs numbers.", fix=fix,
            span=expr.span, fixes=fixes,
        )

    def _yes_no(self, expr: Expr, word: str, beside: Expr | None = None) -> None:
        """A value used with and, or, not (or as a condition): it must be yes or no."""
        kind = self.kind_of(expr)
        if kind is Kind.YES_NO:
            return
        written = expr.line.text_at(expr.span)
        fixes: list[Fix] = []
        if isinstance(beside, Compare) and beside.op == "is":
            # 'x is 1 or 2' means 'x is 1 or x is 2'
            said = beside.line.text_at(beside.left.span)
            fix = f"Did you mean '{said} is {written}'? Each side of '{word}' must be a whole comparison."
            fixes = [Fix(f"Change to '{said} is {written}'", f"{said} is {written}")]
        else:
            fix = "Compare it with something, for example 'total is more than 10'."
        raise AlankarError(
            f"'{written}' is {a(kind)}, not yes or no.", at=expr.line,
            why=f"'{word}' works on yes-or-no values, such as 'age is at least 18'.", fix=fix,
            span=expr.span, fixes=fixes,
        )

    def _compare(self, expr: Compare) -> None:
        if isinstance(expr.left, NothingLiteral) or isinstance(expr.right, NothingLiteral):
            self.kind_of(expr.left, may_be_nothing=True)
            self.kind_of(expr.right, may_be_nothing=True)
            if expr.op not in ("is", "is not"):
                raise AlankarError(
                    f"I can't tell whether something '{expr.word}' nothing.", at=expr.line,
                    why="nothing isn't a number, so it is only checked with 'is nothing' or 'is not nothing'.",
                    fix="Use 'is nothing' or 'is not nothing'.", span=expr.span,
                )
            return
        left, right = self.kind_of(expr.left), self.kind_of(expr.right)
        if left in NUMBERS and right in NUMBERS or left is right is Kind.TEXT:
            return
        if left is right is Kind.YES_NO and expr.op in ("is", "is not"):
            return
        if left is right is Kind.YES_NO:
            raise AlankarError(
                f"I can't tell whether one yes-or-no value '{expr.word}' another.", at=expr.line,
                why="Yes and no can only be compared with 'is' and 'is not'.", fix="Use 'is' or 'is not'.",
                span=expr.span,
            )
        for side, other in ((expr.left, right), (expr.right, left)):  # an answer compared with a number
            if other in NUMBERS and isinstance(side, NameRef) and side.name in self._asked:
                self._learn(self.number_answers, side.name)
        fixes: list[Fix] = []
        fix = "Compare values of the same kind: numbers with numbers, text with text."
        for side in (expr.left, expr.right):
            if isinstance(side, TextLiteral) and _looks_like_number(side.value):
                fix = f"If you meant the number, remove the quotes: {side.value.strip()}."
                fixes = [Fix("Remove the quotes", side.value.strip())]
                break
        raise AlankarError(
            f"I can't compare {a(left)} with {a(right)}.", at=expr.line,
            why=f"'{expr.line.text_at(expr.left.span)}' is {a(left)} and "
                f"'{expr.line.text_at(expr.right.span)}' is {a(right)}.",
            fix=fix, span=expr.span, fixes=fixes,
        )

    def _maybe_nothing(self, ref: NameRef) -> AlankarError:
        line = self._nothing_lines.get(ref.name)
        return AlankarError(
            f"'{ref.name}' might be nothing here.", at=ref.line,
            why=(f"It is given nothing on line {line}" if line else "It may hold nothing") +
                ", and this needs a real value.",
            fix=f"Check it first, for example 'if {ref.name} is not nothing:', and use it in the steps below that.",
            span=ref.span,
        )

    def _maybe_no_value(self, ref: NameRef) -> AlankarError:
        info = self.names[ref.name]
        start = {Kind.TEXT: '""', Kind.DECIMAL: "0.0", Kind.YES_NO: "no"}.get(info.kind, "0")
        return AlankarError(
            f"'{ref.name}' might not have a value here.", at=ref.line,
            why=f"It is given one on line {info.line}, but only when the steps there run.",
            fix=f"Give it a value before those steps, for example '{ref.name} is {start}'.",
            span=ref.span,
        )

    def _unknown_name(self, ref: NameRef) -> AlankarError:
        quoted = f'"{ref.name}"'
        quote_fix = Fix(f"Put {quoted} in double quotes", quoted)
        close = difflib.get_close_matches(ref.name, self.names, n=1, cutoff=0.6)
        if close:
            fix = f"Did you mean '{close[0]}'?"
            fixes = [Fix(f"Change to '{close[0]}'", close[0]), quote_fix]
        else:
            fix = (f"Give it a value first, for example '{ref.name} is 5', or write 'ask for {ref.name}'. "
                   f"If you meant the word itself, put it in double quotes: {quoted}.")
            fixes = [quote_fix]
        return AlankarError(f"I don't know the name '{ref.name}'.", at=ref.line, fix=fix,
                            span=ref.span, fixes=fixes)


def _checked_for_nothing(condition: Expr) -> tuple[set[str], set[str]]:
    """Names a condition proves hold a value: (when it is yes, when it is no).
    'x is not nothing' proves x when yes; 'x is nothing' proves it when no."""
    match condition:
        case Compare(op="is not", left=NameRef(name=name), right=NothingLiteral()):
            return {name}, set()
        case Compare(op="is", left=NameRef(name=name), right=NothingLiteral()):
            return set(), {name}
        case Logic(op="and", left=left, right=right):
            return _checked_for_nothing(left)[0] | _checked_for_nothing(right)[0], set()
    return set(), set()


def _given_nothing_in(sentences) -> dict[str, int]:
    found: dict[str, int] = {}  # each name, and the line where it is first given nothing
    for sentence in sentences:
        if isinstance(sentence, Set) and isinstance(sentence.value, NothingLiteral):
            found.setdefault(sentence.name, sentence.line.number)
        for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
            found = {**_given_nothing_in(inner), **found}
    return found


def a(kind: Kind) -> str:
    """'a whole number', 'a decimal number', 'a yes or no value', but just 'text'."""
    return {Kind.TEXT: "text", Kind.YES_NO: "a yes-or-no value"}.get(kind, f"a {kind}")


def _looks_like_number(text: str) -> bool:
    try:
        float(text.strip())
        return True
    except ValueError:
        return False

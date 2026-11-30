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
from ..reader.tree import (Ask, BinaryOp, Compare, Expr, If, Logic, Repeat, Skip, Stop, While, NameRef, Negate, Not, NumberLiteral, Program, Sentence,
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
        self._found: list[AlankarError] = []

    def check_program(self, program: Program, problems: list[AlankarError] | None = None) -> None:
        """Without `problems`, stop at the first mistake; with it, collect them all."""
        while True:
            self.names, self._asked, self.given, self.loops = {}, set(), set(), 0
            found = self._found = []
            try:
                self.check_steps(program.sentences)
            except _Learned:
                continue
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
                self.kind_of(value)
            case Set(name=name, value=value, line=line):
                self.give(name, self.kind_of(value), line, value.span)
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
                    sentence.kinds.append(self.names[name].kind)
            case If(condition=condition, body=body, otherwise=otherwise):
                self.condition(condition, "if")
                before = set(self.given)
                self.check_steps(body)
                given_if_yes, self.given = self.given, set(before)
                self.check_steps(otherwise or [])
                # After the if, a name is certain to have a value only if both ways gave it one.
                self.given = before | (given_if_yes & self.given)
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
        self.loops += 1
        try:
            self.check_steps(body)
        finally:
            self.loops -= 1
        self.given = before

    def condition(self, expr: Expr, word: str) -> None:
        """The condition of an if or a loop: yes or no."""
        self._yes_no(expr, word)

    def give(self, name: str, kind: Kind, line, span) -> None:
        """Give a name a value of this kind, keeping to 'one kind for a whole life'."""
        if kind is Kind.WHOLE and name in self.decimal_names:
            kind = Kind.DECIMAL  # a whole number is stored as a decimal in a decimal name
        known = self.names.get(name)
        self.given.add(name)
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

    def kind_of(self, expr: Expr) -> Kind:
        match expr:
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
                self.kind_of(left)
                self.kind_of(right)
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


def a(kind: Kind) -> str:
    """'a whole number', 'a decimal number', 'a yes or no value', but just 'text'."""
    return {Kind.TEXT: "text", Kind.YES_NO: "a yes-or-no value"}.get(kind, f"a {kind}")


def _looks_like_number(text: str) -> bool:
    try:
        float(text.strip())
        return True
    except ValueError:
        return False

"""Translating the automation pillar (alankar/bridges/automation): each value and sentence is a call into its bridge.

A plan is: begin it, the steps (each file sentence adds to the plan), show the plan, and if it has changes, ask with
the program's own 'ask' and carry it out with the answer (only yes does anything). Undoing is the same: show, ask,
carry out. A click (and a key that could change or send something) asks first in the same way, unless the bridge says
there is nothing to ask (keys that only move about, or the person already said all)."""

from __future__ import annotations

from ..bridges.automation.pillar import OPERATIONS
from ..kinds import Kind
from . import instructions as ins
from .instructions import Constant, NamedValue


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()
    return target


def value(translator, expr):
    return call(translator, expr.op, [translator.value(v) for v in expr.values])


def _asked(translator, question) -> NamedValue:
    """The person's answer to the question ("yes" without asking, when the question is "")."""
    answer = translator.hidden_name("answer")
    asking, given, after = translator.label(), translator.label(), translator.label()
    nothing = translator.temporary(Kind.YES_NO)
    translator.out.append(ins.Compare(nothing, "is", question, Constant(Kind.TEXT, "")))
    translator.out.append(ins.Branch(nothing, given, asking))
    translator.out.append(ins.Label(asking))
    said = translator.temporary(Kind.TEXT)
    translator.out.append(ins.AskFor(said, translator.calculate("join", question, Constant(Kind.TEXT, " "),
                                                                Kind.TEXT)))
    translator.out.append(ins.StoreName(answer, said))
    translator.out.append(ins.Jump(after))
    translator.out.append(ins.Label(given))
    translator.out.append(ins.StoreName(answer, Constant(Kind.TEXT, "yes")))
    translator.out.append(ins.Label(after))
    return NamedValue(answer, Kind.TEXT)


def _show_ask_carry_out(translator, preview: str, count: str, carry_out: str, given: list) -> None:
    """Show what would change; if anything would, ask, and carry it out with the answer; show what was done."""
    translator.out.append(ins.ShowValue(call(translator, preview, given)))
    how_many = call(translator, count, [])
    none = translator.temporary(Kind.YES_NO)
    asking, skip, after = translator.label(), translator.label(), translator.label()
    translator.out.append(ins.Compare(none, "is", how_many, Constant(Kind.WHOLE, 0)))
    translator.out.append(ins.Branch(none, skip, asking))
    translator.out.append(ins.Label(asking))
    said = translator.temporary(Kind.TEXT)
    translator.out.append(ins.AskFor(said, Constant(Kind.TEXT, "Go ahead? Type yes to make these changes (anything "
                                                               "else changes nothing): ")))
    translator.out.append(ins.ShowValue(call(translator, carry_out, [said])))
    translator.out.append(ins.Jump(after))
    translator.out.append(ins.Label(skip))
    call(translator, carry_out, [Constant(Kind.TEXT, "")])  # (nothing to do: the plan is put away)
    translator.out.append(ins.Label(after))


def plan(translator, sentence) -> None:
    undo = translator.value(sentence.undo) if sentence.undo is not None else Constant(Kind.TEXT, "")
    call(translator, "plan begin", [undo])
    translator.steps(sentence.body)
    _show_ask_carry_out(translator, "plan preview", "plan count", "plan carry out", [])


def file_move(translator, sentence) -> None:
    call(translator, sentence.op, [translator.value(sentence.path), translator.value(sentence.target)])


def planned(translator, action) -> None:
    """copy, delete, make the folder, inside a plan."""
    given = [translator.value(action.path)] + ([translator.value(action.target)] if action.target is not None else [])
    call(translator, action.action, given)


def step(translator, sentence) -> None:
    given = [translator.value(v) for v in sentence.values]
    if sentence.op == "undo":
        _show_ask_carry_out(translator, "undo preview", "undo count", "undo carry out", given)
    elif sentence.op in ("click", "press"):
        question = call(translator, f"{sentence.op} question", given)
        call(translator, sentence.op, [*given, _asked(translator, question)])
    else:
        call(translator, sentence.op, given)

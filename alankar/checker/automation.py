"""Checking the automation pillar's values, blocks and sentences (alankar/bridges/automation/pillar.py).

'plan these changes:' marks the file sentences in its steps as planned (the translator makes them additions to the
plan); moving and renaming a file are only written there, and nothing inside writes a file, so nothing changes before
the person agrees. 'fill in form with details' takes a table of box names to text, rewritten here as the two lists
the bridge is given."""

from __future__ import annotations

import itertools

from ..bridges.automation.pillar import APP_WINDOW, OPERATIONS, TEXTS
from ..errors import AlankarError
from ..kinds import Kind, TableKind

_names = itertools.count()


def _a(kind) -> str:
    from .checker import a
    if kind == APP_WINDOW:
        return "a program window"
    if kind == TEXTS:
        return "a list of text"
    return a(kind)


def check_values(checker, op: str, values: list, line) -> None:
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given == wanted:
            continue
        written = line.text_at(value.span) if value.span else "this"
        fix = ("Use the name given by 'open the program ... and call it', or 'the window titled ...'."
               if wanted == APP_WINDOW else "Give it a value of that kind.")
        raise AlankarError(f"'{operation.words}' needs {_a(wanted)} here, but '{written}' is {_a(given)}.", at=line,
                           fix=fix, span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    if step.op == "fill" and len(step.values) == 2:
        _fill_lists(checker, step)
    if step.op == "undo":
        if getattr(checker, "planning", 0):
            raise AlankarError("Changes can't be undone inside a plan of changes.", at=step.line,
                               fix="Undo them before or after 'plan these changes:'.")
        checker._text(step.values[0], "the undo file")
        return
    check_values(checker, step.op, step.values, step.line)


def _fill_lists(checker, step) -> None:
    """fill in form with details: details, a table of box names to text, as two lists (its names, its texts)."""
    from ..reader.tree import BuildList, Lookup, NameRef
    window, table = step.values
    line, span = step.line, table.span
    kind = checker.kind_of(table)
    if not (isinstance(kind, TableKind) and kind.key is Kind.TEXT and kind.value is Kind.TEXT):
        written = line.text_at(span) if span else "this"
        raise AlankarError(f"'fill in ... with' needs a table of box names to text, but '{written}' is {_a(kind)}.",
                           at=line, fix="For example: details is a table of \"Name\" to \"Asha\", \"City\" to \"Pune\".",
                           span=span)
    names = BuildList(line, None, f"automation_box_{next(_names)}", table, span=span)
    names.each = NameRef(line, names.name, span=span)
    texts = BuildList(line, None, f"automation_box_{next(_names)}", table, span=span)
    texts.each = Lookup(line, table, NameRef(line, texts.name, span=span), span=span)
    step.values = [window, names, texts]


def check_plan(checker, plan) -> None:
    from .checker import _every_node
    from ..reader.tree import Plan, WriteFile
    if getattr(checker, "planning", 0):
        raise AlankarError("A plan of changes can't be made inside another.", at=plan.line,
                           fix="Put all the changes in one 'plan these changes:'.")
    if plan.undo is not None:
        checker._text(plan.undo, "the undo file")
    for node in _every_node(plan.body):
        if isinstance(node, WriteFile):
            raise AlankarError("A file can't be written inside 'plan these changes:'.", at=node.line,
                               why="Nothing inside a plan is done until the person has seen the whole plan and "
                                   "agreed; writing a file would happen before that.",
                               fix="Write it before the plan, or after it.")
        if isinstance(node, Plan) and node is not plan:
            raise AlankarError("A plan of changes can't be made inside another.", at=node.line,
                               fix="Put all the changes in one 'plan these changes:'.")
    checker.planning = 1
    try:
        checker.check_steps(plan.body)
    finally:
        checker.planning = 0


def check_move(checker, move) -> None:
    if not getattr(checker, "planning", 0):
        what = "moved" if move.op == "move" else "renamed"
        raise AlankarError(f"A file is {what} only inside 'plan these changes:'.", at=move.line,
                           why="Then the person sees every change, and agrees, before anything is changed; and it "
                               "can be undone.",
                           fix=f"Write 'plan these changes:' above it, and move this line in below it.")
    checker._text(move.path, "the file")
    checker._text(move.target, "where it goes" if move.op == "move" else "its new name")


def mark_planned(checker, action) -> None:
    """copy, delete and make the folder, inside a plan: planned too. A plan never removes a file for good, and never
    puts a copy over a file: so 'permanently' and 'replacing it' aren't written inside one."""
    action.planned = bool(getattr(checker, "planning", 0))
    if action.planned and action.action == "delete_file_permanently":
        raise AlankarError("A file isn't deleted permanently inside 'plan these changes:'.", at=action.line,
                           why="A plan's changes can be undone: a file it deletes goes to the Recycle Bin.",
                           fix="Leave out 'permanently', or delete it permanently outside the plan.")
    if action.planned and action.action == "copy_file_replacing":
        raise AlankarError("A copy doesn't replace a file inside 'plan these changes:'.", at=action.line,
                           why="A plan never overwrites anything: a copy going where a file is already gets a name "
                               "of its own, which the plan shows.",
                           fix="Leave out ', replacing it', or copy it outside the plan.")

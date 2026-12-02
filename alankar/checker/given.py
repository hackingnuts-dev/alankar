"""What a taught sentence does to the values it is given.

A taught sentence works on the real thing it is given, as 'for each' works on the list's own items: 'jump
player' changes the player. So, before the program is checked, each sentence's steps are read for what they do
to each input:

- "new": the input is given a new value ('change number to number times 2', 'ask for name'), which goes back
  into the name, field or item of a list the sentence was given;
- "inside": something inside it is changed (a field of a record, the items of a list, a sprite moved or hidden),
  which changes the real thing directly.

Handing an input on to another sentence that changes it, or to a game operation that changes a sprite, counts
too (worked out until nothing more is learned, so sentences that use each other are known). Whoever wants a
value of its own to change gives the sentence a copy: 'jump a copy of player'.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import fields, is_dataclass

from ..bridges.games.pillar import CHANGES_FIRST
from ..kinds import Kind
from ..reader.tree import (AddToEnd, AiStep, Ask, AskAI, Call, ChangeItem, CopyOf, Expr, FieldRef, ForEach, ForRange,
                           GameStep, GameValue, GetPage, Item, Measure, NameRef, ReadFile, Remove, RunProgram, Set,
                           SetEntry, Take, Teach, Unpack)

MAIN = ""  # the key of a sentence's value (the one written after its words); named values go by their names

# Each sentence (by its words) -> what it does to each input (MAIN or a named value's name): "new" or "inside".
# Sentences with the same words for different kinds of record are put together: a use may mean any of them.
CHANGED_BY_SENTENCES: ContextVar[dict] = ContextVar("changed_by_sentences", default={})

_NOT_INSIDE = {"line", "kind", "item_kind", "kinds", "param_kind", "result_kind", "dispatch", "changes"}


def root_of(expr) -> NameRef | None:
    """The name a value is part of ('player' for player's x, item 2 of players, ...), or None for a value made
    there and then (a number written out, a sum, a copy, a sentence's answer)."""
    while True:
        match expr:
            case NameRef():
                return expr
            case FieldRef(record=record):
                expr = record
            case Item(items=items):
                expr = items
            case _:
                return None


def stronger(a: str | None, b: str | None) -> str | None:
    return "new" if "new" in (a, b) else a or b


def own_values(node, top: bool = True):
    """The values written in this sentence itself (not in the steps moved in below it, which are checked as
    sentences of their own)."""
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from own_values(item, False)
        return
    if isinstance(node, dict):
        for item in node.values():
            yield from own_values(item, False)
        return
    if isinstance(node, Teach) or not is_dataclass(node) or isinstance(node, (type, Kind)):
        return
    if not top and not isinstance(node, Expr):
        return  # a sentence inside this one
    if isinstance(node, Expr):
        yield node
    for f in fields(node):
        if f.name not in _NOT_INSIDE:
            yield from own_values(getattr(node, f.name, None), False)


def call_inputs(call: Call):
    """What a use of a sentence gives it: (MAIN or the named value's name, the value)."""
    if call.argument is not None:
        yield MAIN, call.argument
    for name, value, _ in call.named:
        yield name, value


def changed_by_calls(sentence, registry: dict | None = None):
    """The names this sentence's own values change by giving them to a taught sentence (or to a game operation)
    that changes them: (the name, where it is written, "new" or "inside", the use)."""
    registry = CHANGED_BY_SENTENCES.get() if registry is None else registry
    for node in own_values(sentence):
        if isinstance(node, Call) and node.via is None and node.name in registry:
            done = registry[node.name]
            for key, value in call_inputs(node):
                how, root = done.get(key), root_of(value)
                if how and root is not None:
                    yield root.name, root.span, ("new" if how == "new" and value is root else "inside"), node
    if isinstance(sentence, GameStep):  # (a game value changes nothing)
        if sentence.op in CHANGES_FIRST and sentence.values:
            root = root_of(sentence.values[0])
            if root is not None:
                yield root.name, root.span, "inside", sentence


def _every_node(node):
    """Every sentence and value in these steps, not those of sentences taught inside them."""
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from _every_node(item)
        return
    if isinstance(node, dict):
        for item in node.values():
            yield from _every_node(item)
        return
    if isinstance(node, Teach) or not is_dataclass(node) or isinstance(node, (type, Kind)):
        return
    yield node
    for f in fields(node):
        if f.name not in _NOT_INSIDE:
            yield from _every_node(getattr(node, f.name, None))


def every_teach(node):
    """Every taught sentence, including those taught inside others and inside other steps."""
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from every_teach(item)
        return
    if not is_dataclass(node) or isinstance(node, (type, Kind)) or isinstance(node, Expr):
        return
    if isinstance(node, Teach):
        yield node
    for f in fields(node):
        if f.name in ("body", "otherwise", "attempt", "cases", "started"):
            yield from every_teach(getattr(node, f.name, None))


_NEW = (Ask, Unpack, Measure, RunProgram, GetPage, AskAI, AiStep, ReadFile, ForEach, ForRange)


def _what_steps_do(teach: Teach, registry: dict) -> dict:
    """What this sentence's steps do to each of its inputs (by the name it goes by inside)."""
    inputs = ([teach.param] if teach.param else []) + [name for name, _, _ in teach.options]
    done: dict = {}

    def note(name, how):
        if name in inputs:
            done[name] = stronger(done.get(name), how)

    for node in _every_node(teach.body):
        match node:
            case Set(constant=True):
                pass
            case Set(name=name, path=path):
                note(name, "inside" if path else "new")
            case AddToEnd(name=name) | Remove(name=name) | SetEntry(name=name):
                note(name, "inside")
            case ChangeItem(name=name) if name:
                note(name, "inside")
            case Take(items=items):
                root = root_of(items)
                if root is not None:
                    note(root.name, "inside")
            case Ask(names=names) | Unpack(names=names):
                for name, _ in names:
                    note(name, "new")
            case GameStep(op=op, values=values) | GameValue(op=op, values=values) if op in CHANGES_FIRST and values:
                root = root_of(values[0])
                if root is not None:
                    note(root.name, "inside")
        if isinstance(node, _NEW) and not isinstance(node, (Ask, Unpack)) and isinstance(getattr(node, "name", None),
                                                                                         str):
            note(node.name, "new")
        if isinstance(node, Call) or isinstance(node, GameStep):
            for name, _, how, _ in changed_by_calls(node, registry):
                note(name, how)
    return done


def work_out_changes(sentences) -> dict:
    """Fill in every taught sentence's 'changes', and give back what each sentence (by its words) does to each
    of its inputs (see CHANGED_BY_SENTENCES)."""
    teaches = list(every_teach(sentences))
    registry: dict = {}
    while True:
        learned = False
        for teach in teaches:
            done = _what_steps_do(teach, registry)
            if done != teach.changes:
                teach.changes = done
                learned = True
        registry = {}
        for teach in teaches:
            by_key = registry.setdefault(teach.name, {})
            for name, how in teach.changes.items():
                key = MAIN if name == teach.param else name
                by_key[key] = stronger(by_key.get(key), how)
        if not learned:
            return registry


def thing_written(expr) -> tuple | None:
    """A value that is a thing of the program's (a name, or a field or an item of one), as (its name, the steps
    to it); None for a value made there and then."""
    path = []
    while True:
        match expr:
            case NameRef(name=name):
                return name, tuple(reversed(path))
            case FieldRef(record=record, field=field):
                path.append(("field", field))
                expr = record
            case Item(items=items, position=position, then=then):
                for f in reversed(then):
                    path.append(("field", f))
                path.append(("item", repr(_plain(position))))
                expr = items
            case CopyOf():
                return None
            case _:
                return None


def _plain(expr):
    """A value as written, for comparing two of them (without where they are written)."""
    if isinstance(expr, list):
        return [_plain(e) for e in expr]
    if not is_dataclass(expr) or isinstance(expr, (type, Kind)):
        return expr
    return (type(expr).__name__,) + tuple(_plain(getattr(expr, f.name)) for f in fields(expr)
                                         if f.name not in ("line", "span", "kind", "field_span", "name_span"))


def same_thing(a: tuple, b: tuple) -> bool:
    """Are these (from thing_written) the same thing, or one inside the other?"""
    (name_a, path_a), (name_b, path_b) = a, b
    if name_a != name_b:
        return False
    shorter = min(len(path_a), len(path_b))
    return path_a[:shorter] == path_b[:shorter]

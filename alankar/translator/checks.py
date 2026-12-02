"""Leaving out position checks that can't fail.

Reading 'item i of numbers' checks that i is a position the list has. Inside a counting loop,

    for each i from 1 to the length of numbers:
        total is total plus item i of numbers

the check can't fail: i only takes the values 1 to the length, and nothing in the loop changes the length.
More generally, for a loop 'for each i from S to E', every 'item i of X' in its steps (also in loops inside it)
is safe when S is at least 1 and E is at most X's length, provided the steps change neither i nor X's length.
X can be a name ('numbers'), a field ('team's scores'), or an item of another list that the steps don't
change at all ('item k of b').

Such a loop is built twice. Before it, a few comparisons check S and E once (and that each 'item k of b' is
there); if they pass, the loop's own copy reads and writes the lists' memory directly, through the address of
their items, worked out once before the loop; that is what lets LLVM turn the loop into vector instructions.
If they don't pass, the other copy runs, with every check, so a mistake is reported exactly as before. When
the loop is 'from 1 to the length of X' itself, nothing needs checking and only the fast copy is built.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..kinds import ListKind
from ..reader.tree import (AddToEnd, ChangeItem, FieldRef, ForRange, Item, Length, NameRef, NumberLiteral,
                           Remember, Forget, Remove, SetEntry, Take, Teach)


def _every_node(node):
    from ..checker.checker import _every_node as walk
    yield from walk(node)


def changed_names(sentences, item_changes_count: bool) -> set[str]:
    """Names these steps give a value or change (item_changes_count: also 'change item ... of x')."""
    from ..checker.checker import _changed_names
    found: set[str] = set()
    for node in _every_node(sentences):
        if isinstance(node, ChangeItem):
            if item_changes_count:
                found.add(node.name)
            continue
        found |= {name for name, _ in _changed_names(node)}
        if isinstance(node, Take) and isinstance(node.items, NameRef):
            found.add(node.items.name)
        elif isinstance(node, (AddToEnd, SetEntry, Remove)):
            found.add(node.name)
        elif isinstance(node, (Remember, Forget)):
            found.add(" remembered")
        elif isinstance(node, Teach):
            continue
    return found


def key(expr) -> tuple | None:
    """What a list expression is, to tell when two are the same list (None: not one this works with)."""
    match expr:
        case NameRef(name=name):
            return ("name", name)
        case FieldRef(record=record, field=name):
            inner = key(record)
            return None if inner is None else ("field", inner, name)
        case Item(position=position, items=items, then=[]):
            inner, where = key(items), _position_key(position)
            return None if inner is None or where is None else ("item", where, inner)
    return None


def _position_key(expr):
    match expr:
        case NameRef(name=name):
            return ("name", name)
        case NumberLiteral(value=int() as n):
            return ("number", n)
    return None


def _root(expr) -> str | None:
    while isinstance(expr, (FieldRef, Item)):
        expr = expr.record if isinstance(expr, FieldRef) else expr.items
    return expr.name if isinstance(expr, NameRef) else None


def _names_in(expr) -> set[str]:
    return {node.name for node in _every_node(expr) if isinstance(node, NameRef)}


@dataclass
class Guarded:
    """One list a loop's counter indexes: its expression, and every read and change of 'item <counter> of it'."""
    items: object
    reads: list = field(default_factory=list)    # Item nodes
    writes: list = field(default_factory=list)   # ChangeItem nodes
    proven: bool = False                         # the loop is 'from 1 to the length of' this very list


@dataclass
class Plan:
    lists: list[Guarded]

    @property
    def needs_guard(self) -> bool:
        return not all(g.proven for g in self.lists)


def plan(loop: ForRange) -> Plan | None:
    """Which position checks of this loop can be left out, if its start and end are right (None: none)."""
    if loop.down:
        return None
    counter = loop.name
    resized = changed_names(loop.body, item_changes_count=False)
    changed = changed_names(loop.body, item_changes_count=True)
    if counter in changed:
        return None
    found: dict[tuple, Guarded] = {}

    def usable(items) -> bool:
        """Can this list be worked out once before the loop, and keep its length through it?"""
        if key(items) is None or not isinstance(items.kind, ListKind):
            return False
        if isinstance(items, Item):  # item k of b: k and b must not change in the loop at all
            return not (_names_in(items) & changed)
        return _root(items) not in resized

    nodes = list(_every_node(loop.body))
    written = {id(node.item) for node in nodes if isinstance(node, ChangeItem)}
    for node in nodes:
        if id(node) in written:
            continue  # (the item a ChangeItem changes: counted as the change)
        item = node.item if isinstance(node, ChangeItem) else node
        if not isinstance(item, Item) or not (isinstance(item.position, NameRef) and item.position.name == counter):
            continue
        if not usable(item.items):
            continue
        group = found.setdefault(key(item.items), Guarded(item.items))
        (group.writes if isinstance(node, ChangeItem) else group.reads).append(node)
    if not found:
        return None
    starts_at_one = isinstance(loop.start, NumberLiteral) and isinstance(loop.start.value, int) and loop.start.value >= 1
    for group in found.values():
        group.proven = (starts_at_one and isinstance(loop.end, Length) and key(loop.end.operand) == key(group.items)
                        and not isinstance(group.items, Item))
    return Plan(list(found.values()))

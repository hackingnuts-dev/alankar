"""Translator, the database pillar: 'keep what is remembered'. Once a program says it, 'remember' gives each record
to the database bridge (alk_db_...), field by field, and 'every student ...' and 'forget ...' ask the database for the
records instead of the program's own list. Which database (a local file, SQLite, PostgreSQL) is decided when the
program runs, so nothing here depends on it.

What 'every student whose ...' finds is always worked out by the program itself, with the condition as written: the
database is only told the plain parts it can check too ('marks are more than 80', each value given on its own), so
it sends fewer records. Every database therefore gives the same answer, whatever its own rules for comparing."""

from __future__ import annotations

import dataclasses

from ..errors import AlankarError
from ..kinds import Kind, ListKind, RecordKind
from ..reader.tree import (Compare, DateLiteral, Every, FieldRef, Forget, KeepRemembered, Logic, NameRef, Not,
                           NumberLiteral, Remember, TextLiteral, YesNoLiteral)
from . import instructions as ins
from .instructions import Constant, NamedValue

_CODES = {Kind.TEXT: "t", Kind.WHOLE: "w", Kind.DECIMAL: "d", Kind.YES_NO: "y", Kind.DATE: "D"}
_TOOLS = {Kind.TEXT: "text", Kind.WHOLE: "whole", Kind.DECIMAL: "decimal", Kind.YES_NO: "yes_no", Kind.DATE: "date"}
_SQL = {"is": "=", "is not": "<>", "more": ">", "less": "<", "at least": ">=", "at most": "<="}
_MIRRORED = {"is": "is", "is not": "is not", "more": "less", "less": "more", "at least": "at most",
             "at most": "at least"}


def schema_of(kind: RecordKind) -> str:
    """The fields a database keeps, and their kinds: "name:t,marks:w"."""
    return ",".join(f"{name}:{_CODES[field]}" for name, field in kind.fields)


class DatabaseTranslation:
    keeps_records = False

    def database_begin(self, line) -> None:
        """Before the program's first step: the bridge is given the program's own stop."""
        from .web import WEB_TARGETS
        if self.target not in WEB_TARGETS or self.target == "web":
            where = "a page" if self.target == "web" else f"a program built for {self.target}"
            raise AlankarError(f"{where[0].upper()}{where[1:]} can't keep what is remembered in a database yet.",
                               at=line, why="Records are kept by a program running on Windows: in a file, SQLite or "
                                            "PostgreSQL.",
                               fix="Keep them in the website the page asks (its steps remember, and answer with "
                                   "'every ...'), or leave out 'keep what is remembered'.")
        from ..bridges.healthcare.records import seals_records
        if seals_records(self.program_sentences):
            self.text_tool("db_seal", Kind.YES_NO)  # (patients' records: kept encrypted)
        self.text_tool("db_begin", Kind.YES_NO)

    def database_sentence(self, sentence) -> bool:
        """Translate a database sentence; False if it isn't one (or, without a database, isn't one here)."""
        match sentence:
            case KeepRemembered():
                return True  # (the program's records go to the database from its first line: see database_begin)
            case Remember(value=value) if self.keeps_records:
                record = self.value(value)
                self._give_fields(record)
                self.text_tool("db_insert", Kind.YES_NO, Constant(Kind.TEXT, record.kind.type_name),
                               Constant(Kind.TEXT, schema_of(record.kind)))
                return True
            case Forget(value=value):
                self._forget(value)
                return True
        return False

    def _give_fields(self, record) -> None:
        for index, (_, field) in enumerate(record.kind.fields):
            value = self.temporary(field)
            self.out.append(ins.GetField(value, record, index))
            self.text_tool(f"db_value_{_TOOLS[field]}", Kind.YES_NO, value)

    def _forget(self, every: Every) -> None:
        """forget every student whose ...: the students kept are the others (every one, if there is no 'whose')."""
        kind: ListKind = every.kind
        if every.condition is None:
            kept = self.temporary(kind)
            self.out.append(ins.MakeList(kept, ()))
        else:
            others = dataclasses.replace(every, condition=Not(every.condition.line, every.condition,
                                                               kind=Kind.YES_NO, span=every.condition.span))
            kept = self.value(others)
        if not self.keeps_records:
            self.out.append(ins.StoreName(f"remembered {kind.item.type_name}", kept))
            return
        held = self.hidden_name("kept")
        self.out.append(ins.StoreName(held, kept))
        record_kind: RecordKind = kind.item
        self.text_tool("db_replace_begin", Kind.YES_NO, Constant(Kind.TEXT, record_kind.type_name),
                       Constant(Kind.TEXT, schema_of(record_kind)))
        self._each(NamedValue(held, kind), lambda record: (self._give_fields(record),
                                                           self.text_tool("db_row", Kind.YES_NO)))
        self.text_tool("db_replace_end", Kind.YES_NO)

    def _each(self, items: NamedValue, step) -> None:
        """step(item) for each item of a list."""
        length, position = self.hidden_name("length"), self.hidden_name("position")
        counted = self.temporary(Kind.WHOLE)
        self.out.append(ins.ListLength(counted, items))
        self.out.append(ins.StoreName(length, counted))
        self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
        top, inside, end = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE), NamedValue(length, Kind.WHOLE)))
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        item = self.temporary(items.kind.item)
        self.out.append(ins.ListItem(item, items, NamedValue(position, Kind.WHOLE), ""))
        step(item)
        added = self.calculate("plus", NamedValue(position, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
        self.out.append(ins.StoreName(position, added))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end))

    def stored_records(self, every: Every) -> NamedValue:
        """The records of every's kind in the database (those it can rule out by the plain parts of the condition
        left out): a list of the program's own."""
        kind: ListKind = every.kind
        record_kind: RecordKind = kind.item
        for field, op, value in _plain_parts(every.condition, every.name, record_kind):
            given = self.value(value)
            if given.kind not in _TOOLS:
                continue
            self.text_tool(f"db_value_{_TOOLS[given.kind]}", Kind.YES_NO, given)
            self.text_tool("db_where", Kind.YES_NO, Constant(Kind.TEXT, field), Constant(Kind.TEXT, _SQL[op]))
        found = self.text_tool("db_select", Kind.WHOLE, Constant(Kind.TEXT, record_kind.type_name),
                               Constant(Kind.TEXT, schema_of(record_kind)))
        count, row, records = self.hidden_name("found"), self.hidden_name("row"), self.hidden_name("records")
        self.out.append(ins.StoreName(count, found))
        empty = self.temporary(kind)
        self.out.append(ins.MakeList(empty, ()))
        self.out.append(ins.StoreName(records, empty))
        self.out.append(ins.StoreName(row, Constant(Kind.WHOLE, 1)))
        top, inside, end = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "at most", NamedValue(row, Kind.WHOLE), NamedValue(count, Kind.WHOLE)))
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        values = tuple(self.text_tool(f"db_{_TOOLS[field]}", field, NamedValue(row, Kind.WHOLE),
                                      Constant(Kind.WHOLE, column))
                       for column, (_, field) in enumerate(record_kind.fields, start=1))
        record = self.temporary(record_kind)
        self.out.append(ins.MakeRecord(record, values))
        self.out.append(ins.ListAdd(NamedValue(records, kind), record))
        added = self.calculate("plus", NamedValue(row, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
        self.out.append(ins.StoreName(row, added))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end))
        return NamedValue(records, kind)


def _plain_parts(condition, name: str, kind: RecordKind) -> list:
    """The parts of a condition joined by 'and' that compare one of the record's own fields with a value that
    doesn't depend on the record and can't fail: (field, op, value). Text only for 'is' (databases sort text in
    their own ways); a yes or no likewise."""
    if condition is None:
        return []
    if isinstance(condition, Logic) and condition.op == "and":
        return _plain_parts(condition.left, name, kind) + _plain_parts(condition.right, name, kind)
    if not isinstance(condition, Compare) or condition.op not in _SQL:
        return []
    for field_side, value_side, op in ((condition.left, condition.right, condition.op),
                                       (condition.right, condition.left, _MIRRORED[condition.op])):
        if (isinstance(field_side, FieldRef) and isinstance(field_side.record, NameRef)
                and field_side.record.name == name and _fixed(value_side, name)):
            found = kind.field(field_side.field)
            if found is None:
                return []
            field = found[1]
            if field in (Kind.TEXT, Kind.YES_NO) and op != "is":
                return []
            if field not in _TOOLS:
                return []
            return [(field_side.field, op, value_side)]
    return []


def _fixed(value, name: str) -> bool:
    """A value that is the same for every record, and can't fail: a literal, or a name (or its field) other than
    the record's own."""
    if isinstance(value, (NumberLiteral, TextLiteral, YesNoLiteral, DateLiteral)):
        return True
    if isinstance(value, NameRef):
        return value.name != name
    if isinstance(value, FieldRef):
        return _fixed(value.record, name)
    return False

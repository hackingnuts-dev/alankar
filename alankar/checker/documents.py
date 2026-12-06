"""Checking the documents and print pillar's values and sentences (alankar/bridges/documents/pillar.py).

'add X to report' is read as the ordinary 'add' (a Set: report is report plus X); when report is a document it is
this pillar's, and what X is decides what is added: a part ('the heading ...', 'the bar chart of ...'), text (a
paragraph), a list of text or numbers (a list with bullets), a list of records or of lists, or a table (a table).

Tables and charts reach the bridge as text. Here they are rewritten, with the language's own values, as the lists of
text the bridge takes: 'the table of items' becomes its headings (the records' fields, as words) and 'a list of (a
list of item's name joined with "", ...) for each item in items'; a chart becomes its names and its numbers. So
numbers are written in a table as 'show' writes them."""

from __future__ import annotations

import itertools

from ..bridges.documents.pillar import DOCUMENT, OPERATIONS, PARTS, ROWS, TEXTS
from ..errors import AlankarError
from ..kinds import ChoiceKind, Kind, ListKind, RecordKind, TableKind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL, Kind.HUGE)
SIMPLE = (Kind.TEXT, Kind.WHOLE, Kind.DECIMAL, Kind.HUGE, Kind.YES_NO, Kind.DATE)
_names = itertools.count(1)
_HOW = {"a document": "Make one first: 'report is a new document'."}


def _a(kind) -> str:
    from .checker import a
    if kind == TEXTS:
        return "a list of text"
    if kind == ROWS:
        return "a list of lists of text"
    return a(kind)


def check_values(checker, op: str, values: list, line, span) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given == wanted or (wanted is Kind.TEXT and given is Kind.NOTHING):
            continue
        written = line.text_at(value.span) if value.span else "this"
        wants = _a(wanted)
        extra = " (millimetres are written as whole numbers)" if wanted is Kind.WHOLE and given is Kind.DECIMAL \
            else ""
        raise AlankarError(f"'{operation.words}' needs {wants} here{extra}, but '{written}' is {_a(given)}.",
                           at=line, why=_HOW.get(wants, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    if expr.op in PARTS:
        written = expr.line.text_at(expr.span) if expr.span else OPERATIONS[expr.op].words
        raise AlankarError(f"'{written}' is part of a document, so it is written in 'add ... to': 'add {written} to "
                           f"report' (where report is 'a new document').", at=expr.line,
                           why="A heading, table, chart or picture goes in a document where it is added; it isn't a "
                               "value of its own.", fix=f"Write 'add {written} to' and the document's name.",
                           span=expr.span)
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    check_values(checker, "print question", step.values, step.line, None)


# --- adding to a document --------------------------------------------------------------------------------------------

def _is_document(checker, target) -> bool:
    try:
        return checker.kind_of(target) == DOCUMENT
    except AlankarError:
        return False


def _join(line, value):
    """value as text, as 'joined with' writes it."""
    from ..reader.tree import BinaryOp, TextLiteral
    return BinaryOp(line, "join", TextLiteral(line, "", span=value.span), value, "joined with", span=value.span)


def _texted(checker, value, what: str):
    kind = checker.kind_of(value)
    if kind is Kind.TEXT:
        return value
    if kind in SIMPLE or isinstance(kind, ChoiceKind):
        made = _join(value.line, value)
        checker.kind_of(made)
        return made
    written = value.line.text_at(value.span) if value.span else "this"
    raise AlankarError(f"{what} is text or a number, but '{written}' is {_a(kind)}.", at=value.line,
                       fix="Give it text, or a number.", span=value.span)


def _words(field: str) -> str:
    """A field's name as a column's heading: unit_price -> Unit price."""
    words = field.replace("_", " ")
    return words[:1].upper() + words[1:]


def _each(line, each, source, span):
    from ..reader.tree import BuildList
    return BuildList(line, each, f"document_item_{next(_names)}", source, span=span)


def _rows(checker, value, line):
    """A list of records, a list of lists, or a table, as (headings, rows): headings a list of text (or None, for
    none), rows a list of lists of text. None if it is none of those."""
    from ..reader.tree import ListLiteral, Lookup, NameRef, TextLiteral
    kind = checker.kind_of(value)
    span = value.span
    if isinstance(kind, ListKind) and isinstance(kind.item, RecordKind):
        fields = [(name, field) for name, field in kind.item.fields if field in SIMPLE or isinstance(field, ChoiceKind)]
        if not fields:
            return None
        built = _each(line, None, value, span)
        cells = [_texted_field(line, NameRef(line, built.name, span=span), name, field, span) for name, field in fields]
        built.each = ListLiteral(line, cells, span=span)
        headings = ListLiteral(line, [TextLiteral(line, _words(name), span=span) for name, _ in fields], span=span)
        return headings, built
    if isinstance(kind, ListKind) and isinstance(kind.item, ListKind):
        inner = kind.item.item
        if not (inner in SIMPLE or isinstance(inner, ChoiceKind)):
            return None
        outer = _each(line, None, value, span)
        row = NameRef(line, outer.name, span=span)
        cells = _each(line, None, row, span)
        cell = NameRef(line, cells.name, span=span)
        cells.each = cell if inner is Kind.TEXT else _join(line, cell)
        outer.each = cells
        return None, outer
    if isinstance(kind, TableKind) and (kind.key in SIMPLE or isinstance(kind.key, ChoiceKind)) and \
            (kind.value in SIMPLE or isinstance(kind.value, ChoiceKind)):
        built = _each(line, None, value, span)
        key = NameRef(line, built.name, span=span)
        found = Lookup(line, value, key, span=span)
        built.each = ListLiteral(line, [key if kind.key is Kind.TEXT else _join(line, key),
                                        found if kind.value is Kind.TEXT else _join(line, found)], span=span)
        return None, built
    return None


def _texted_field(line, record, name, field, span):
    from ..reader.tree import FieldRef
    value = FieldRef(line, record, name, span, span=span)
    return value if field is Kind.TEXT else _join(line, value)


def _chart(checker, value, line):
    """A table of names to numbers, a list of numbers, or a list of records, as (names or None, numbers as text)."""
    from ..reader.tree import FieldRef, Lookup, NameRef
    from .checker import an
    kind = checker.kind_of(value)
    span = value.span
    if isinstance(kind, TableKind) and kind.value in NUMBERS:
        names = _each(line, None, value, span)
        key = NameRef(line, names.name, span=span)
        names.each = key if kind.key is Kind.TEXT else _join(line, key)
        numbers = _each(line, None, value, span)
        numbers.each = _join(line, Lookup(line, value, NameRef(line, numbers.name, span=span), span=span))
        return names, numbers
    if isinstance(kind, ListKind) and kind.item in NUMBERS:
        numbers = _each(line, None, value, span)
        numbers.each = _join(line, NameRef(line, numbers.name, span=span))
        return None, numbers
    if isinstance(kind, ListKind) and isinstance(kind.item, RecordKind):
        named = next((n for n, f in kind.item.fields if f is Kind.TEXT or isinstance(f, ChoiceKind)), None)
        counted = next((n for n, f in kind.item.fields if f in NUMBERS), None)
        if counted is None:
            raise AlankarError(f"A chart draws numbers, but {an(kind.item.type_name)} has no number in it.", at=line,
                               fix="Chart a list of records with a number field, a list of numbers, or a table of "
                                   "names to numbers.", span=span)
        numbers = _each(line, None, value, span)
        numbers.each = _join(line, FieldRef(line, NameRef(line, numbers.name, span=span), counted, span, span=span))
        names = None
        if named is not None:
            names = _each(line, None, value, span)
            field = FieldRef(line, NameRef(line, names.name, span=span), named, span, span=span)
            names.each = field if kind.item.fields[[n for n, _ in kind.item.fields].index(named)][1] is Kind.TEXT \
                else _join(line, field)
        return names, numbers
    written = line.text_at(span) if span else "this"
    raise AlankarError(f"A chart draws a table of names to numbers, a list of numbers, or a list of records with a "
                       f"number in each, but '{written}' is {_a(kind)}.", at=line,
                       fix="'sales is a table of \"Jan\" to 120, \"Feb\" to 340', then 'add the bar chart of sales "
                           "to report'.", span=span)


def _number(line, value, span):
    from ..reader.tree import NumberLiteral
    return NumberLiteral(line, value, span=span)


def added(checker, sentence) -> bool:
    """'add X to report', where report is a document: this pillar's. Works out what is added (sentence.document_op)
    and what it is given (sentence.document_values, after the document)."""
    from ..reader.tree import BinaryOp, DocumentValue, NameRef
    value = sentence.value
    if not (isinstance(value, BinaryOp) and value.op == "plus" and value.word == "add" and not sentence.path):
        return False
    target, item = value.left, value.right
    if not _is_document(checker, target):
        return False
    sentence.into_document = True
    sentence.kind = DOCUMENT
    line, span = sentence.line, item.span
    if isinstance(item, DocumentValue) and item.op in PARTS:
        op, given = item.op, list(item.values)
        if op in ("text", "heading"):
            given[0] = _texted(checker, given[0], f"'{OPERATIONS[op].words}'")
        elif op == "footer":
            given[0] = _texted(checker, given[0], "'the footer'")
        elif op == "picture":
            from ..bridges.vision.pillar import PICTURE
            if checker.kind_of(given[0]) == PICTURE:
                written = line.text_at(given[0].span) if given[0].span else "the picture"
                raise AlankarError(f"A picture goes in a document from its file, but '{written}' is a picture "
                                   f"the program holds.", at=line,
                                   fix=f"Save it first ('save {written} to \"picture.png\"'), then add the picture "
                                       f"\"picture.png\".", span=given[0].span)
        elif op == "table":
            rows, headings = given
            found = _rows(checker, rows, line)
            if found is None:
                written = line.text_at(rows.span) if rows.span else "this"
                raise AlankarError(f"A table is made from a list of records, a list of lists, or a table, but "
                                   f"'{written}' is {_a(checker.kind_of(rows))}.", at=line,
                                   fix="Give it a list of records ('items'), or a list of lists of text.",
                                   span=rows.span)
            derived, made = found
            given = [headings if headings is not None else derived, made]
        elif op == "chart":
            kind_word, numbers, title = given
            names, made = _chart(checker, numbers, line)
            given = [kind_word, _texted(checker, title, "A chart's title"), names, made]
        sentence.document_op = op
        sentence.document_values = given
    else:
        kind = checker.kind_of(item)
        if kind in SIMPLE or isinstance(kind, ChoiceKind):
            sentence.document_op = "text"
            sentence.document_values = [_texted(checker, item, "Text in a document"), _number(line, 0, span),
                                        _number(line, 0, span)]
        elif isinstance(kind, ListKind) and (kind.item in SIMPLE or isinstance(kind.item, ChoiceKind)):
            built = _each(line, None, item, span)
            each = NameRef(line, built.name, span=span)
            built.each = each if kind.item is Kind.TEXT else _join(line, each)
            sentence.document_op = "bullets"
            sentence.document_values = [built]
        elif (found := _rows(checker, item, line)) is not None:
            sentence.document_op = "table"
            sentence.document_values = list(found)
        else:
            written = line.text_at(span) if span else "this"
            raise AlankarError(f"I can't add '{written}' ({_a(kind)}) to a document.", at=line,
                               why="A document takes text, a list (shown with bullets), a list of records or a table "
                                   "(shown as a table), and parts such as 'the heading ...', 'the bar chart of ...' "
                                   "and 'the picture ...'.", fix="Add one of those.", span=span)
    operation = OPERATIONS[sentence.document_op]
    for value_, wanted in zip(sentence.document_values, operation.takes):
        if value_ is None:
            continue
        given = checker.kind_of(value_)
        if given != wanted:
            written = line.text_at(value_.span) if value_.span else "this"
            raise AlankarError(f"'{operation.words}' needs {_a(wanted)} here, but '{written}' is {_a(given)}.",
                               at=line, fix="Give it a value of that kind.", span=value_.span)
    return True


def saved(checker, step) -> bool:
    """'save report to "report.pdf"' is read as the AI pillar's 'save'; with a document it is this pillar's."""
    from ..reader.tree import TextLiteral
    if step.op not in ("save", "document save") or len(step.values) < 2:
        return False
    if not _is_document(checker, step.values[0]):
        return False
    step.op = "document save"
    check_values(checker, "save", step.values, step.line, None)
    name = step.values[1]
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(".pdf"):
        raise AlankarError(f"\"{name.value}\" doesn't end with .pdf.", at=step.line,
                           why="A document is saved as a PDF, which any computer or phone can open and print.",
                           fix="End the name with .pdf.", span=name.span)
    return True


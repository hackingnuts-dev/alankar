"""Reading JSON: the kind of value, and the bridge function each operation becomes (json.c).

    the JSON in page                          reads JSON text (a mistake in it: a failure, saying where)   a JSON value
    data's daily                              a field of an object                                         a JSON value
    item 2 of data                            an item of a list                                            a JSON value
    for each day in data                      each item of a list                                          JSON values
    the length of data                        a list's items, an object's fields, text's letters           a whole number
    the fields of data                        an object's field names, in order                            a list of text
    data is null, data is not null            whether it is JSON's null                                    yes or no
    the kind of data                          "text", "number", "true or false", "null", "list", "object"  text
    data as text, as a number, as a whole number, as yes or no, as a list of ..., as a table of ...
                                              Alankar's own values (a mistake: a failure, saying where)

'show data' shows text as its own text, and anything else as JSON. 'x as JSON' (writing) is the other way round:
'the JSON in (student as JSON)' reads it back.
"""

from __future__ import annotations

from ...kinds import Kind, ListKind, OutsideKind, TableKind
from ..outside import register_text

JSON = OutsideKind("JSON value", "a JSON value")
register_text("JSON value", "alk_js_text")

# What 'as ...' is written as, and the kind it makes: (words, the bridge's letter). After 'a list of' and 'a table
# of', the plural words.
SINGLE = ((("text",), "t"), (("a", "number"), "d"), (("a", "decimal", "number"), "d"),
          (("a", "whole", "number"), "w"), (("yes", "or", "no"), "b"), (("a", "json", "value"), "j"))
PLURAL = ((("text",), "t"), (("numbers",), "d"), (("decimal", "numbers"), "d"), (("whole", "numbers"), "w"),
          (("yes", "or", "no", "values"), "b"), (("json", "values"), "j"))
LETTER_KINDS = {"t": Kind.TEXT, "d": Kind.DECIMAL, "w": Kind.WHOLE, "b": Kind.YES_NO, "j": JSON}


def kind_of_how(how: str):
    """The kind 'as ...' makes, from the bridge's letters: "Ld" is a list of decimal numbers."""
    if how[0] == "L":
        return ListKind(kind_of_how(how[1:]))
    if how[0] == "T":
        return TableKind(Kind.TEXT, kind_of_how(how[1:]))
    return LETTER_KINDS[how]


def read_target(words: list[str]) -> tuple[str, int] | None:
    """After 'as': the bridge's letters and how many words they took, or None if these words aren't a kind
    JSON can become."""
    def plural(at: int) -> tuple[str, int] | None:
        for start, letter in (("lists", "L"), ("tables", "T")):
            if words[at:at + 2] == [start, "of"]:
                inner = plural(at + 2)
                return (letter + inner[0], inner[1] + 2) if inner else None
        for written, letter in PLURAL:
            if tuple(words[at:at + len(written)]) == written:
                return letter, len(written)
        return None

    for start, letter in ((("a", "list", "of"), "L"), (("a", "table", "of"), "T")):
        if tuple(words[:3]) == start:
            inner = plural(3)
            return (letter + inner[0], inner[1] + 3) if inner else None
    for written, letter in SINGLE:
        if tuple(words[:len(written)]) == written:
            return letter, len(written)
    return None


OPERATIONS = {
    "read": "alk_js_read", "field": "alk_js_field", "item": "alk_js_item", "length": "alk_js_length",
    "fields": "alk_js_fields", "items": "alk_js_items", "as": "alk_js_as", "is null": "alk_js_is_null",
    "is not null": "alk_js_is_null", "kind": "alk_js_kind",
}


def json_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import JsonValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, JsonValue):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from json_nodes(sentence.body)


def uses_json(sentences) -> bool:
    """Every JSON value starts as 'the JSON in ...', so a program that has one uses the bridge."""
    return next(json_nodes(sentences), None) is not None

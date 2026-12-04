"""Checking the security and encryption pillar's values and sentences (alankar/bridges/security/pillar.py:
OPERATIONS): each is given values of the kinds its operation takes; a private key is never written to a file or a
record of what happens; and the warnings (strict mode makes them mistakes): a broken fingerprint (MD5, SHA-1), and
a password written in the program itself."""

from __future__ import annotations

from ..bridges.security.pillar import (BROKEN, HASH_NAMES, KEY, KEY_PAIR, OPERATIONS, PASSWORD_AT, PRIVATE_KEY,
                                       security_nodes)
from ..errors import AlankarError
from ..kinds import Kind, ListKind, RecordKind


def check_values(checker, op: str, values: list, line) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given == wanted or (wanted == KEY and given in (PRIVATE_KEY, KEY_PAIR)):
            continue
        if wanted == KEY:
            raise AlankarError(f"'{operation.words}' needs a private key here, but '{line.text_at(value.span)}' is "
                               f"{a(given)}.", at=line,
                               why="Only a private key can sign, or decrypt what was encrypted for its public key.",
                               fix="Use a key pair's private key ('keys's private key', after 'keys is a new key "
                                   "pair'), or one loaded with 'the private key from \"me.key\" with the password "
                                   "...'.", span=value.span)
        if given in (PRIVATE_KEY, KEY_PAIR) and wanted is Kind.TEXT:
            raise AlankarError(f"'{operation.words}' needs text here, but '{line.text_at(value.span)}' is "
                               f"{a(given)}.", at=line,
                               why="A public key is text, made to be shared; a private key is never text.",
                               fix="Use the public key: 'keys's public key'.", span=value.span)
        raise AlankarError(f"'{operation.words}' needs {a(wanted)} here, but '{line.text_at(value.span)}' is "
                           f"{a(given)}.", at=line, fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line)
    return OPERATIONS[expr.op].gives


def check_step(checker, sentence) -> None:
    check_values(checker, sentence.op, sentence.values, sentence.line)


def _holds_a_key(kind) -> bool:
    if kind == PRIVATE_KEY:
        return True
    if isinstance(kind, RecordKind):
        return any(_holds_a_key(k) for _, k in kind.fields)
    if isinstance(kind, ListKind):
        return _holds_a_key(kind.item)
    return False


def never_written(checker, value, kind, where: str) -> None:
    """A private key (or a key pair, or anything holding one) is never written to a file or a record of what
    happens."""
    if _holds_a_key(kind):
        raise AlankarError(f"A private key is never written to {where}, so '{value.line.text_at(value.span)}' "
                           f"can't be.", at=value.line,
                           why="Anyone who reads the file could then sign as you, and open everything encrypted "
                               "for you.",
                           fix="Save it encrypted, with 'save keys's private key to \"me.key\" with the password "
                               "...', or write only the public key ('keys's public key').", span=value.span)


def security_warnings(sentences) -> list[AlankarError]:
    """Likely mistakes that don't stop a build (strict mode makes them mistakes): a broken fingerprint, and a
    password written in the program."""
    from ..reader.tree import TextLiteral
    found: list[AlankarError] = []
    for node in security_nodes(sentences):
        if node.op in ("hash", "hash file"):
            name = getattr(node.values[1], "hash_name", "sha-256")
            if name in BROKEN:
                found.append(AlankarError(
                    f"{BROKEN[name]} is broken: two different files can be made with the same {BROKEN[name]}, so it "
                    f"doesn't prove a file is the one you expect.", at=node.line,
                    fix=f"Use the SHA-256 instead; keep {BROKEN[name]} only to check an old file against an old "
                        f"fingerprint (strict mode refuses it).", warning=True))
        at = PASSWORD_AT.get(node.op)
        if at is not None and at < len(node.values) and isinstance(node.values[at], TextLiteral):
            password = node.values[at]
            found.append(AlankarError(
                "This password is written in the program, so anyone who has the program, or its source, can read "
                "it.", at=node.line,
                fix="Ask for it when the program runs (\"ask 'Password?' and call it password\"), or read it from "
                    "the environment (strict mode refuses one written in the program).",
                span=password.span, warning=True))
    found.sort(key=lambda w: w.line or 0)
    return found


def hash_words(node) -> str:
    return HASH_NAMES.get(getattr(node.values[1], "hash_name", "sha-256"), "SHA-256")

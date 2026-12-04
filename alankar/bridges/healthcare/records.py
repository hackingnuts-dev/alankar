"""Patient records are kept encrypted by default.

A program's remembered records are kept (with 'keep what is remembered') sealed in their file, with a key made from
a password (bridges/security/sealed_records.c, through libsodium), when the program
    - says so: 'keep what is remembered, encrypted'; or
    - doesn't say 'keep what is remembered, unencrypted', and either uses the healthcare pillar or remembers
      records of a kind that holds patients' details (PATIENT_KINDS).
A healthcare program that says 'unencrypted' is built, with a warning."""

from __future__ import annotations

PATIENT_KINDS = frozenset({"patient", "visit", "appointment", "diagnosis", "prescription", "medication", "allergy",
                           "admission", "symptom", "vaccination", "consultation", "treatment"})


def _keeping(sentences):
    from ...reader.tree import KeepRemembered
    return next((s for s in sentences if isinstance(s, KeepRemembered)), None)


def remembers_patients(sentences) -> bool:
    from ...checker.checker import _every_node
    from ...kinds import RecordKind
    from ...reader.tree import Remember, Teach
    for node in _every_node(sentences):
        if isinstance(node, Remember):
            kind = getattr(node.value, "kind", None)
            if isinstance(kind, RecordKind) and kind.type_name.lower() in PATIENT_KINDS:
                return True
    return any(isinstance(s, Teach) and remembers_patients(s.body) for s in sentences)


def is_health_related(sentences) -> bool:
    from .pillar import uses_healthcare
    return uses_healthcare(sentences) or remembers_patients(sentences)


def seals_records(sentences) -> bool:
    """Are this program's kept records encrypted?"""
    keeping = _keeping(sentences)
    if keeping is None:
        return False
    if keeping.encryption is not None:
        return keeping.encryption == "encrypted"
    return is_health_related(sentences)


def unencrypted_warning(sentences) -> list:
    """A note for a health program that keeps its records unencrypted on purpose."""
    from ...errors import AlankarError
    keeping = _keeping(sentences)
    if keeping is not None and keeping.encryption == "unencrypted" and is_health_related(sentences):
        return [AlankarError("This program keeps patients' records unencrypted.", at=keeping.line,
                             why="Anyone who can read its .data file can read them.",
                             fix="Leave out ', unencrypted' to keep them encrypted.")]
    return []

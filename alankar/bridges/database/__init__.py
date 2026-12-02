"""The database pillar's bridge: where 'remember' keeps its records once a program says 'keep what is remembered'.

    database_bridge.c   built once into database_bridge.obj (kept in Alankar's cache) and linked into a program that
                        keeps its records: a local file, SQLite (Windows' own winsqlite3.dll) or PostgreSQL (its
                        libpq.dll), chosen when the program runs by ALANKAR_DATABASE, so the program never changes.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
BRIDGE = HERE / "database_bridge.c"
BRIDGE_FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-"]


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(BRIDGE, BRIDGE_FLAGS)


def link_inputs() -> list:
    """What a program that keeps its records is linked with."""
    return [bridge_object()]


def keeps_records(sentences) -> bool:
    from ...reader.tree import KeepRemembered
    return any(isinstance(s, KeepRemembered) for s in sentences)

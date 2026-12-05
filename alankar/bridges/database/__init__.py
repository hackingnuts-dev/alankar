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


def sqlite_object() -> Path:
    """SQLite (its amalgamation, from 'alankar install records'), built for Linux by Zig once."""
    from ...tools.install import sqlite_folder
    from ..linux import compile_bridge
    return compile_bridge(sqlite_folder() / "sqlite3.c", flags=SQLITE_FLAGS)


# SQLite's own recommended settings, for a program that is one file with no dynamic loading
SQLITE_FLAGS = ["-DSQLITE_THREADSAFE=1", "-DSQLITE_DEFAULT_MEMSTATUS=0", "-DSQLITE_OMIT_LOAD_EXTENSION=1",
                "-DSQLITE_DQS=0", "-DSQLITE_OMIT_DEPRECATED=1", "-DSQLITE_LIKE_DOESNT_MATCH_BLOBS=1"]


def linux_inputs() -> list:
    """database_bridge.c built for Linux by Zig, with SQLite built in when it is here ('alankar install records');
    without it, records are still kept in a file, and a program asked for SQLite says how to get it."""
    from ...tools.install import sqlite_installed
    from ..linux import compile_bridge
    if sqlite_installed():
        return [compile_bridge(BRIDGE), sqlite_object()]
    return [compile_bridge(BRIDGE, flags=["-DALANKAR_NO_SQLITE=1"])]


def keeps_records(sentences) -> bool:
    from ...reader.tree import KeepRemembered
    return any(isinstance(s, KeepRemembered) for s in sentences)

"""The database pillar's bridge: where 'remember' keeps its records once a program says 'keep what is remembered'.

    database_bridge.c   built once into database_bridge.obj (kept in Alankar's cache) and linked into a program that
                        keeps its records: a local file, SQLite (Windows' own winsqlite3.dll) or PostgreSQL (its
                        libpq.dll), chosen when the program runs by ALANKAR_DATABASE, so the program never changes.
    postgres_helper.c   on Linux: alankar-postgres, placed beside a program that keeps records, through which it
                        reaches PostgreSQL (libpq needs glibc; the program stays one static file that runs anywhere)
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


HELPER = HERE / "postgres_helper.c"
HELPER_NAME = "alankar-postgres"
HELPER_GLIBC = "2.28"  # (the oldest glibc it needs: 2018's, so it runs on nearly every Linux)


def postgres_helper() -> Path:
    """alankar-postgres (postgres_helper.c), built by Zig once, for glibc, and kept in Alankar's cache: how a
    program built for Linux (one static file, with musl) keeps records in PostgreSQL, whose libpq needs glibc.
    Zig builds it from Windows too: it uses nothing of this computer's, only dlopen."""
    import hashlib
    import os
    import subprocess
    import tempfile
    from ...errors import BuildError
    from ..build import cache_folder
    from ..linux import zig
    flags = ["-target", f"x86_64-linux-gnu.{HELPER_GLIBC}", "-std=gnu11", "-O2", "-s", "-fno-sanitize=all", "-ldl"]
    made = hashlib.sha256(HELPER.read_bytes() + "\0".join(flags).encode())
    try:
        import ziglang
        made.update(str(Path(ziglang.__file__).parent).encode())
    except ImportError:
        pass
    folder = cache_folder() / "linux-bridges"
    folder.mkdir(parents=True, exist_ok=True)
    result = folder / f"{HELPER_NAME}-{made.hexdigest()[:16]}"
    if result.exists():
        return result
    work = Path(tempfile.mkdtemp(prefix=f"{HELPER_NAME}.building-", dir=folder))
    try:
        done = subprocess.run([*zig(), "cc", *flags, str(HELPER), "-o", str(work / HELPER_NAME)],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise BuildError(f"Zig's compiler couldn't build Alankar's {HELPER.name} for Linux:\n"
                             f"{done.stdout}{done.stderr}".strip())
        os.replace(work / HELPER_NAME, result)
    finally:
        for piece in work.iterdir():
            piece.unlink()
        work.rmdir()
    return result


def place_linux_files(exe: Path) -> None:
    """alankar-postgres beside a program for Linux that keeps records (it is started only if PostgreSQL is asked
    for, when the program runs)."""
    import os
    import shutil
    target = Path(exe).parent / HELPER_NAME
    import threading
    fresh = target.with_name(f"{HELPER_NAME}.{os.getpid()}-{threading.get_ident()}.new")  # (then in its place: one running is left alone)
    shutil.copyfile(postgres_helper(), fresh)
    try:
        fresh.chmod(0o755)
    except OSError:
        pass
    os.replace(fresh, target)


def keeps_records(sentences) -> bool:
    from ...reader.tree import KeepRemembered
    return any(isinstance(s, KeepRemembered) for s in sentences)

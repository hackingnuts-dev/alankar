"""The database pillar: 'keep what is remembered'. The same built program keeps its records in a local file (the
default), an SQLite database or PostgreSQL, chosen when it runs by ALANKAR_DATABASE, and gives the same answers in
each. PostgreSQL's tests start a server of their own (on 127.0.0.1, in a folder of the test's), from Alankar's cache
or a PostgreSQL install, and are skipped where there is none."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

SCHOOL = """keep what is remembered
remember a student with name "Asha" and marks 88 and paid yes and joined 3 March 2025 and height 1.62
remember a student with name "Ravi" and marks 72 and paid no and joined 1 April 2025 and height 1.75
remember a student with name "Bea O'Brien'); DROP TABLE student; --" and marks 95 and paid yes and joined 9 May 2025 and height 1.58
show every student whose marks are more than 80, sorted by name
"""

ASKING = """keep what is remembered
if no:
    remember a student with name "" and marks 0 and paid no and joined 1 January 2000 and height 0.0
best is 90
show "over 80: " joined with (every student whose marks are more than 80 and paid is yes, sorted by name)
show "named Ravi: " joined with every student whose name is "Ravi"
show "at least 90 or short: " joined with every student whose marks are at least best or student's height is less than 1.6
show "joined after March: " joined with every student whose joined is after 31 March 2025
show "Bea: " joined with every student whose name is "Bea O'Brien'); DROP TABLE student; --"
show "all: " joined with the length of (every student)
forget every student whose marks are less than 80
show "after forgetting: " joined with every student, sorted by name
"""

ASHA = "a student with name Asha and marks 88 and paid yes and joined 3 March 2025 and height 1.62"
RAVI = "a student with name Ravi and marks 72 and paid no and joined 1 April 2025 and height 1.75"
BEA = "a student with name Bea O'Brien'); DROP TABLE student; -- and marks 95 and paid yes and joined 9 May 2025 and height 1.58"
EXPECTED = [
    "over 80: " + ASHA, BEA,
    "named Ravi: " + RAVI,
    "at least 90 or short: " + BEA,
    "joined after March: " + RAVI, BEA,
    "Bea: " + BEA,
    "all: 3",
    "after forgetting: " + ASHA, BEA,
]


def made(source: str, tmp_path: Path, name: str) -> Path:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    return build(source, tmp_path / f"{name}.exe", path=program).exe


def run(exe: Path, database: str | None, cwd: Path) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k != "ALANKAR_DATABASE"}
    if database is not None:
        env["ALANKAR_DATABASE"] = database
    done = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.replace("\r\n", "\n").splitlines()


@pytest.fixture(scope="module")
def programs(tmp_path_factory):
    folder = tmp_path_factory.mktemp("school")
    return folder, made(SCHOOL, folder, "school"), made(ASKING, folder, "asking")


def _check_store(programs, database, cwd):
    _, school, asking = programs
    assert run(school, database, cwd) == [ASHA, BEA]
    assert run(asking, database, cwd) == EXPECTED  # (another program, finding what the first one kept)
    assert run(asking, database, cwd)[-3:] == ["all: 2", *EXPECTED[-2:]]  # (and what it forgot stays forgotten)


def test_records_are_kept_in_a_file_beside_the_program(programs, tmp_path):
    folder, school, asking = programs
    for exe in (school, asking):
        shutil.copy(exe, tmp_path / exe.name)
    shared = tmp_path / "school.data"
    _check_store(programs, f"file:{shared}", tmp_path)
    lines = shared.read_text(encoding="utf-8").splitlines()
    assert lines[0] == ('student {"name":"Asha","marks":88,"paid":true,"joined":"2025-03-03","height":1.6200000000000001}'
                        ) or lines[0].startswith('student {"name":"Asha","marks":88,"paid":true,"joined":"2025-03-03"')
    assert len(lines) == 2
    # without ALANKAR_DATABASE: beside the program, named after it
    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copy(school, alone / "school.exe")
    run(alone / "school.exe", None, tmp_path)
    run(alone / "school.exe", None, tmp_path)
    assert len((alone / "school.data").read_text(encoding="utf-8").splitlines()) == 6


def test_records_are_kept_in_sqlite(programs, tmp_path):
    _check_store(programs, f"sqlite:{tmp_path / 'school.db'}", tmp_path)
    import sqlite3
    with sqlite3.connect(tmp_path / "school.db") as db:
        rows = db.execute("SELECT name, marks, paid, joined FROM student ORDER BY alankar_order").fetchall()
    assert rows == [("Asha", 88, 1, "2025-03-03"), ("Bea O'Brien'); DROP TABLE student; --", 95, 1, "2025-05-09")]


ON_LINUX = sys.platform.startswith("linux")
EXE = "" if ON_LINUX else ".exe"


def _postgres_bin() -> Path | None:
    """PostgreSQL's programs: on Windows from Alankar's cache or an install; on Linux, the system's (the postgresql
    package puts them in /usr/lib/postgresql/VERSION/bin; its service isn't used: the tests start their own)."""
    places = (sorted(Path("/usr/lib/postgresql").glob("*/bin"), key=lambda p: int(p.parent.name) if
                     p.parent.name.isdigit() else 0, reverse=True) if ON_LINUX else
              [Path.home() / ".alankar" / "cache" / "postgresql" / "pgsql" / "bin",
               *sorted(Path("C:/Program Files/PostgreSQL").glob("*/bin"), reverse=True)])
    for folder in places:
        if (folder / f"postgres{EXE}").exists() and (folder / f"initdb{EXE}").exists():
            return folder
    return None


@pytest.fixture(scope="module")
def postgres(tmp_path_factory):
    """A PostgreSQL server of the tests' own, on 127.0.0.1 only: its address."""
    folder = _postgres_bin()
    if folder is None:
        pytest.skip("PostgreSQL isn't installed (nor in Alankar's cache)")
    data = tmp_path_factory.mktemp("postgres")
    password = data / "password"
    password.write_text("test-only-password", encoding="utf-8")
    subprocess.run([str(folder / f"initdb{EXE}"), "-D", str(data / "data"), "-U", "alankar", f"--pwfile={password}",
                    "-A", "scram-sha-256", "-E", "UTF8", "--no-locale"], check=True, capture_output=True, timeout=180)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # (pg_ctl, not postgres.exe: it starts the server without an administrator's rights, which PostgreSQL insists
    # on; its output goes to a file, so nothing waits on the server's handles)
    pg_ctl = [str(folder / f"pg_ctl{EXE}"), "-D", str(data / "data")]
    # (on Linux its socket file goes in the test's folder too, not /var/run/postgresql, the system service's)
    sockets = f" -k {data}" if ON_LINUX else ""
    subprocess.run([*pg_ctl, "-l", str(data / "log.txt"), "-w", "-t", "120",
                    "-o", f"-p {port} -c listen_addresses=127.0.0.1{sockets}", "start"],
                   check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=180)
    try:
        env = {**os.environ, "PGPASSWORD": "test-only-password"}
        reach = [str(folder / f"psql{EXE}"), "-h", "127.0.0.1", "-p", str(port), "-U", "alankar", "-w"]
        psql = [*reach, "-d", "postgres", "-q"]
        for _ in range(300):
            if subprocess.run([*psql, "-c", "select 1"], capture_output=True, env=env).returncode == 0:
                break
            time.sleep(0.1)
        subprocess.run([*psql, "-c", "CREATE DATABASE school"], check=True, capture_output=True, env=env)
        yield {"address": f"postgresql://alankar:test-only-password@127.0.0.1:{port}/school",
               "psql": [*reach, "-d", "school", "-q", "-A", "-t"], "env": env}
    finally:
        subprocess.run([*pg_ctl, "-m", "fast", "-w", "stop"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=120)


def test_records_are_kept_in_postgresql(programs, postgres, tmp_path):
    _check_store(programs, postgres["address"], tmp_path)
    rows = subprocess.run([*postgres["psql"], "-c", "SELECT name, marks, paid, joined FROM student "
                                                    "ORDER BY alankar_order"],
                          capture_output=True, text=True, encoding="utf-8", env=postgres["env"]).stdout.splitlines()
    assert rows == ["Asha|88|t|2025-03-03", "Bea O'Brien'); DROP TABLE student; --|95|t|2025-05-09"]


def _elf_interpreter(exe: Path) -> bool:
    """Does this Linux program ask for a dynamic loader (is it linked dynamically)?"""
    import struct
    data = exe.read_bytes()
    phoff, = struct.unpack_from("<Q", data, 0x20)
    size, count = struct.unpack_from("<HH", data, 0x36)
    return any(struct.unpack_from("<I", data, phoff + i * size)[0] == 3 for i in range(count))  # (PT_INTERP)


@pytest.mark.skipif(not ON_LINUX, reason="(on Windows, PostgreSQL's libpq.dll is loaded by the program itself)")
def test_on_linux_a_program_that_keeps_records_stays_one_file_with_its_postgresql_helper_beside_it(programs):
    """libpq needs glibc; the program is one static file (musl) that runs on any Linux, so it reaches PostgreSQL
    through alankar-postgres, beside it (glibc, dynamically linked, loading libpq when asked)."""
    folder, school, _ = programs
    assert not _elf_interpreter(school)
    assert _elf_interpreter(folder / "alankar-postgres")


@pytest.mark.skipif(not ON_LINUX, reason="(on Windows, PostgreSQL's libpq.dll is loaded by the program itself)")
def test_on_linux_postgresql_without_its_helper_is_explained(programs, tmp_path):
    _, school, _ = programs
    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copy(school, alone / "school")
    env = {**os.environ, "ALANKAR_DATABASE": "postgresql://nobody:x@127.0.0.1:5432/school"}
    done = subprocess.run([str(alone / "school")], capture_output=True, text=True, env=env, cwd=tmp_path, timeout=60)
    assert done.returncode == 1
    assert "uses alankar-postgres, which 'alankar build' puts beside it, and it isn't in" in done.stderr, done.stderr
    # (and with it, but no file or SQLite asked for, it never starts: records are kept in a file as ever)
    assert run(alone / "school", None, tmp_path) == [ASHA, BEA]


def test_a_database_that_cant_be_reached_is_explained(programs, tmp_path):
    _, school, _ = programs
    env = {**os.environ, "ALANKAR_DATABASE": "mysql://somewhere"}
    done = subprocess.run([str(school)], capture_output=True, text=True, env=env, cwd=tmp_path, timeout=60)
    assert done.returncode == 1
    assert "ALANKAR_DATABASE is 'mysql://somewhere', which isn't a database I know" in done.stderr
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    if _postgres_bin() is not None:
        env = {**os.environ, "ALANKAR_DATABASE": f"postgresql://nobody:x@127.0.0.1:{port}/school"}
        if not ON_LINUX:  # (on Linux, the system's libpq.so.5)
            env["ALANKAR_LIBPQ"] = str(_postgres_bin() / "libpq.dll")
        done = subprocess.run([str(school)], capture_output=True, text=True, env=env, cwd=tmp_path, timeout=60)
        assert done.returncode == 1
        assert "I couldn't connect to the PostgreSQL database (ALANKAR_DATABASE)" in done.stderr


def test_without_keeping_records_last_while_the_program_runs(tmp_path):
    source = """remember a student with name "Asha" and marks 88
remember a student with name "Ravi" and marks 72
forget every student whose marks are less than 80
show every student
forget every student
show the length of (every student)
"""
    exe = made(source, tmp_path, "forgetful")
    assert run(exe, None, tmp_path) == ["a student with name Asha and marks 88", "0"]
    assert not list(tmp_path.glob("*.data"))


def test_a_website_keeps_its_records(tmp_path):
    import urllib.request
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    source = f"""keep what is remembered
serve a website on port {port}
when someone sends a form to /add:
    remember a guest with name the form's name
    reply with "kept"
when someone asks for /guests:
    reply with every guest, sorted by name
"""
    exe = made(source, tmp_path, "guests")
    for round_ in range(2):  # (a second time: the first one's guests are still there)
        site = subprocess.Popen([str(exe)], cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                env={**os.environ, "ALANKAR_DATABASE": f"sqlite:{tmp_path / 'guests.db'}"})
        try:
            for _ in range(200):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.02)
            for name in (["Zoe", "Amir"] if round_ == 0 else ["Mia"]):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/add", data=f"name={name}".encode()) as answer:
                    assert answer.read() == b"kept"
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/guests") as answer:
                guests = answer.read().decode()
        finally:
            site.kill()
            site.communicate(timeout=10)
    assert guests == '[{"name": "Amir"}, {"name": "Mia"}, {"name": "Zoe"}]'


def problem(source: str) -> str:
    found = analyse(source).problems
    assert found, "expected a mistake"
    return str(found[0])


def test_mistakes_with_kept_records_are_explained():
    assert "can't be kept in a database: it is a list" in problem(
        'keep what is remembered\nremember a student with name "Asha" and marks a list of 1, 2\n')
    assert "is written at the left edge" in problem('if yes:\n    keep what is remembered\n')
    assert "already keeps what is remembered" in problem('keep what is remembered\nkeep what is remembered\n')
    assert "'forget' lets remembered records go" in problem(
        'marks is a list of 1, 2\nforget every mark in marks whose mark is 1\n'
        if False else 'remember a student with name "Asha" and marks 88\nforget 5\n')
    assert "No teacher is remembered" in problem(
        'remember a student with name "Asha" and marks 88\nforget every teacher\n')


def test_a_page_cant_keep_records_yet(tmp_path):
    from alankar.backend.web import build_for_web
    from alankar.errors import AlankarError
    source = 'keep what is remembered\nremember a student with name "Asha" and marks 88\n'
    with pytest.raises(AlankarError, match="A page can't keep what is remembered in a database yet"):
        build_for_web(source, tmp_path / "page.alk", tmp_path / "page_web")


def test_every_may_come_before_remember_where_records_are_kept_or_in_a_website():
    keeping = ('keep what is remembered\nshow the length of (every student)\n'
               'remember a student with name "Asha" and marks 88\n')
    assert analyse(keeping).problems == []
    website = ('serve a website on port 8000\nwhen someone asks for /:\n    reply with every student\n'
               'when someone sends a form to /add:\n'
               '    remember a student with name the form\'s name and marks 1\n    reply with "ok"\n')
    assert analyse(website).problems == []
    plain = 'show the length of (every student)\nremember a student with name "Asha" and marks 88\n'
    assert "No student is remembered (yet)" in str(analyse(plain).problems[0])


def test_a_record_kind_learned_early_gives_way_to_what_a_later_read_knows():
    """'every booking' before its 'remember' borrows what a first read learned; when a later read knows a name's
    kind better (code, made a decimal at /cancel), the records take that kind, rather than being refused."""
    source = """serve a website on port 8000
keep what is remembered
when someone sends a form to /book:
    taken is the length of (every booking)
    code is 1
    remember a booking with code code and guest "a"
    reply with "ok"
when someone sends a form to /cancel:
    code is 0
    try to code is the number in the form's code; if that fails:
        code is 0
    reply with "ok"
"""
    assert analyse(source).problems == []

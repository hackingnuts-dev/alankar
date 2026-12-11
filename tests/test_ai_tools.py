"""The AI tools: 'alankar rulebook', 'alankar new' and the sandbox programs run in for 'alankar mcp'."""

import json
import socket
import sys
import threading
import tomllib
from pathlib import Path

import pytest

from alankar.ai import rulebook as book
from alankar.compiler import analyse, build, read_source
from alankar.reader.patterns import load_table
from alankar.tools import new, sandbox
from alankar.tools.cli import main


# --- the rulebook ----------------------------------------------------------------------------------------------

def test_the_rulebook_is_made_from_the_language_itself():
    whole = book.rulebook()
    for sentence in load_table().sentences:
        assert f"\n{sentence.name}: " in whole, sentence.name
    assert book.writing_rules().startswith("- One sentence per line.")
    assert "Reply with the complete program only" not in whole   # (that is only for 'alankar write''s AI)


def test_the_basics_say_how_to_work_and_list_every_topic():
    basics = book.basics()
    assert "## How to work" in basics and "alankar check" in basics
    assert len(basics) < 40_000            # (one tool answer an assistant reads whole)
    names = book.topics()
    assert len(names) == len(set(names)) and "A website" in names
    for name in names:
        assert f"- {name}\n" in basics
        assert book.topic(name).startswith(f"- {name}")


def test_a_topic_is_found_by_a_word_of_its_name():
    assert book.topic("website").startswith("- A website")
    assert "The topics are:" in book.topic("teleporting")


def test_the_reference_finds_sentences_and_maths():
    assert book.search("read a file").startswith("read: ")
    assert "maths: x with 2 decimal places" in book.search("decimal places")
    assert book.search("xyzzy plugh").startswith("Nothing in Alankar mentions")


def test_alankar_rulebook_writes_a_part(tmp_path, capsys):
    out = tmp_path / "rules.md"
    assert main(["rulebook", "--part", "basics", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == book.basics()


# --- alankar new -----------------------------------------------------------------------------------------------

def test_new_makes_a_project_ready_for_assistants(tmp_path):
    folder = tmp_path / "Price Check"
    said = []
    assert new.make(folder, say=said.append) == 0
    program = folder / "price_check.alk"
    assert not analyse(read_source(program), program).problems
    assert (folder / "ALANKAR-RULES.md").read_text(encoding="utf-8") == book.rulebook()
    assert (folder / "CLAUDE.md").read_text(encoding="utf-8") == "@AGENTS.md\n"
    assert "ALANKAR-RULES.md" in (folder / "AGENTS.md").read_text(encoding="utf-8")
    command, args = new.server_command()
    claude = json.loads((folder / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["alankar"]
    assert claude == {"command": command, "args": args}
    vscode = json.loads((folder / ".vscode" / "mcp.json").read_text(encoding="utf-8"))["servers"]["alankar"]
    assert vscode == {"type": "stdio", "command": command, "args": args}
    codex = tomllib.loads((folder / ".codex" / "config.toml").read_text(encoding="utf-8"))["mcp_servers"]["alankar"]
    assert codex == {"command": command, "args": args}
    assert ".alankar/" in (folder / ".gitignore").read_text(encoding="utf-8")


def test_new_leaves_a_folder_with_files_alone_unless_told(tmp_path):
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")
    said = []
    assert new.make(tmp_path, say=said.append) == 1 and "--force" in said[0]
    (tmp_path / "AGENTS.md").write_text("my own", encoding="utf-8")
    assert new.make(tmp_path, force=True, say=said.append) == 0
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "my own"
    assert (tmp_path / "notes.txt").read_text(encoding="utf-8") == "mine"


def test_from_source_the_server_is_started_with_this_python():
    assert new.server_command() == (sys.executable, ["-m", "alankar", "mcp"])


# --- the sandbox ---------------------------------------------------------------------------------------------

class _OnePage:
    """A web page on this computer, to see whether a sandboxed program can reach it."""

    def __init__(self):
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        # (no time limit on waiting: the page must still answer however long the tests before it take; on a slow
        # computer, building the probe and the sandboxed run took over a minute. The thread ends with the tests.)
        threading.Thread(target=self._answer, daemon=True).start()

    def _answer(self):
        try:
            while True:
                connection, _ = self.server.accept()
                connection.settimeout(30)
                with connection:
                    connection.recv(65536)
                    connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\nConnection: close\r\n\r\nreached")
        except OSError:
            pass


PROBE = """ask "What is your name?" and call it name
show "Hello, " joined with name
write "made here" to the file made.txt
read the file data.txt and call it data
show "Data: " joined with data
try to read the file "{outside}"; if that fails:
    show "reading outside: refused"
try to write "x" to the file "{escape}"; if that fails:
    show "writing outside: refused"
try to get the page at "http://127.0.0.1:{port}/"; if that fails:
    show "network: refused"
"""


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    """A program that tries what a sandboxed program may and may not do, built once."""
    work = tmp_path_factory.mktemp("sandbox")
    outside = work / "secret.txt"
    outside.write_text("not for the sandbox", encoding="utf-8")
    page = _OnePage()
    project = work / "project"
    project.mkdir()
    (project / "data.txt").write_text("beside it", encoding="utf-8")
    program = project / "probe.alk"
    program.write_text(PROBE.format(outside=outside.as_posix(), escape=(work / "escaped.txt").as_posix(),
                                    port=page.port), encoding="utf-8")
    made = build(read_source(program), work / "out" / ("probe.exe" if sys.platform == "win32" else "probe"),
                 path=program)
    return made.exe, project, work


def test_a_sandboxed_program_has_its_own_folder_and_nothing_else(probe):
    exe, project, work = probe
    ran = sandbox.run(exe, work / "run", input_text="Asha\n", seconds=60, data_from=project)
    assert ran.code == 0, ran.errors
    assert "Hello, Asha" in ran.output and "Data: beside it" in ran.output
    assert "reading outside: refused" in ran.output
    assert "writing outside: refused" in ran.output and not (work / "escaped.txt").exists()
    if sys.platform == "win32" or sandbox.landlock_abi() >= 4:
        assert "network: refused" in ran.output
    assert ran.made == ["made.txt"] and (work / "run" / "made.txt").read_text(encoding="utf-8").strip() == "made here"
    assert "sandbox" in ran.isolation


def test_with_the_network_it_is_not_shut_in(probe):
    exe, project, work = probe
    ran = sandbox.run(exe, work / "open-run", input_text="Asha\n", seconds=60, network=True, data_from=project)
    assert ran.code == 0, ran.errors
    assert "network: refused" not in ran.output and "reading outside: refused" not in ran.output
    assert "no sandbox" in ran.isolation
    (work / "escaped.txt").unlink()


def test_a_program_that_never_ends_is_stopped(tmp_path):
    program = tmp_path / "forever.alk"
    program.write_text("repeat forever:\n    wait 1 second\n", encoding="utf-8")
    made = build(read_source(program), tmp_path / "out" / ("forever.exe" if sys.platform == "win32" else "forever"),
                 path=program)
    ran = sandbox.run(made.exe, tmp_path / "run", seconds=2)
    assert ran.timed_out and ran.code is None and ran.seconds < 30


def test_output_is_kept_to_a_size_an_assistant_can_read(tmp_path):
    program = tmp_path / "chatty.alk"
    program.write_text('for each n from 1 to 100000:\n    show "a line of output, again and again"\n',
                       encoding="utf-8")
    made = build(read_source(program), tmp_path / "out" / ("chatty.exe" if sys.platform == "win32" else "chatty"),
                 path=program)
    ran = sandbox.run(made.exe, tmp_path / "run", seconds=60)
    assert ran.code == 0
    assert len(ran.output) < sandbox.OUTPUT_LIMIT + 200 and "more bytes not kept]" in ran.output


def test_a_sandboxed_run_shows_only_the_program_s_own_output(tmp_path):
    """Nothing of the sandbox's own reaches the output an assistant reads: on Linux, Python 3.14 warned about the
    Landlock structure (a packed ctypes structure that didn't name its layout) on every run."""
    program = tmp_path / "hello.alk"
    program.write_text('show "Hello"\n', encoding="utf-8")
    made = build(read_source(program), tmp_path / "out" / ("hello.exe" if sys.platform == "win32" else "hello"),
                 path=program)
    ran = sandbox.run(made.exe, tmp_path / "run", seconds=60)
    assert ran.code == 0 and ran.output.strip() == "Hello" and ran.errors.strip() == "", ran.errors

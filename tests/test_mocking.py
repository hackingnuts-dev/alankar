"""Mocking: 'while testing, pretend ...' replaces files, web pages and the AI in 'alankar test' only."""

import subprocess

import pytest

from alankar.compiler import build

PROGRAM = '''while testing, pretend the file notes.txt says "hi"
while testing, pretend the page at "https://example.com" says "Hello"
while testing, pretend the AI answers "Paris" to "What is the capital of France?"
while testing, pretend the AI answers "I don't know"

to first line of a path:
    read the file path and call it text
    give back text

to capital:
    ask the AI "What is the capital of France?" and call it reply
    give back reply

test that first line of "notes.txt" is "hi"
test that the file notes.txt exists
test that capital is "Paris"
add "second" to the end of the file notes.txt
test that first line of "notes.txt" is "hi" joined with a new line joined with "second"
delete the file notes.txt
test that not (the file notes.txt exists)
get the page at "https://example.com"
test that page is "Hello"
ask the AI "anything?"
test that answer is "I don't know"
show "ready"
'''


def _run(source, tmp_path, testing):
    exe = build(source, tmp_path / "program.exe", testing=testing).exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30, cwd=tmp_path)


@pytest.mark.windows_only("internet")
def test_pretend_files_pages_and_answers_while_testing(tmp_path):
    result = _run(PROGRAM, tmp_path, testing=True)
    out = result.stdout.decode().splitlines()
    assert result.returncode == 0, out
    assert out[-1] == "7 tests: 7 passed, 0 failed."
    assert all(line.startswith("passed:") for line in out[:7]) and out[7] == "ready"
    assert not (tmp_path / "notes.txt").exists()  # the real disk was never touched


def test_pretending_does_nothing_when_the_program_is_simply_run(tmp_path):
    (tmp_path / "notes.txt").write_text("real\n", encoding="utf-8")
    source = 'while testing, pretend the file notes.txt says "hi"\nread the file notes.txt\nshow contents\n'
    assert _run(source, tmp_path, testing=False).stdout.decode().strip() == "real"
    assert _run(source + "test that contents is \"hi\"\n", tmp_path, testing=True).stdout.decode().splitlines()[:2] == [
        "hi", "passed: Line 4: test that contents is \"hi\""]


def test_a_deleted_pretend_file_can_not_be_read(tmp_path):
    source = ('while testing, pretend the file notes.txt says "hi"\ndelete the file notes.txt\n'
              'try to read the file notes.txt; if that fails:\n    show "gone"\ntest that yes\n')
    assert _run(source, tmp_path, testing=True).stdout.decode().splitlines()[0] == "gone"

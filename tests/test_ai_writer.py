"""`alankar write`, with a pretend AI so the tests need no network or key."""

from pathlib import Path

import pytest

from alankar.ai import AIError, file_name_for, write_program
from alankar.ai.writer import extract_program, system_prompt
from alankar.tools import cli


class ScriptedAI:
    """Answers with the replies given, in order, and remembers what it was asked."""

    def __init__(self, *replies: str):
        self.replies = list(replies)
        self.asked: list[list[dict]] = []

    def __call__(self, messages):
        self.asked.append([dict(m) for m in messages])
        return self.replies.pop(0)


def test_the_ai_is_taught_every_sentence_in_the_pattern_table():
    prompt = system_prompt()
    for form in ("show {value}", "set {name} to {value}", "{name} is {value}"):
        assert form in prompt


def test_a_clean_program_is_accepted_first_time():
    ai = ScriptedAI('```alankar\nshow "Hello"\n```')
    result = write_program("say hello", ask=ai)
    assert result.clean and result.attempts == 1
    assert result.program == 'show "Hello"\n'


def test_mistakes_are_sent_back_in_the_compilers_words_and_fixed():
    ai = ScriptedAI("```\nshow totl\n```", '```alankar\ntotal is 5\nshow total\n```')
    result = write_program("show five", ask=ai)
    assert result.clean and result.attempts == 2
    feedback = ai.asked[1][-1]["content"]
    assert "I don't know the name 'totl'" in feedback


def test_gives_up_after_the_attempts_run_out():
    ai = ScriptedAI("shw 1", "shw 2")
    result = write_program("show a number", ask=ai, attempts=2)
    assert not result.clean and result.attempts == 2
    assert "I don't recognise this sentence" in result.problems[0]


def test_a_request_alankar_cannot_do_yet_is_explained():
    ai = ScriptedAI("CANNOT: Alankar has no repeat sentence yet.")
    with pytest.raises(AIError, match="no repeat sentence"):
        write_program("repeat hello 10 times", ask=ai)


def test_extract_program_without_a_code_block():
    assert extract_program('  show "a"  \n  show 1\n\n') == 'show "a"\nshow 1\n'


def test_file_names_come_from_the_description():
    assert file_name_for("Write a program that says hello to the world") == "says_hello_world.alk"
    assert file_name_for("!!!") == "program.alk"


def test_cli_saves_without_overwriting(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "say_hello.alk").write_text("keep me", encoding="utf-8")
    monkeypatch.setattr("alankar.ai.writer.chat", lambda messages, model: '```\nshow "Hello"\n```')
    assert cli.main(["write", "say hello"]) == 0
    assert (tmp_path / "say_hello.alk").read_text(encoding="utf-8") == "keep me"
    assert (tmp_path / "say_hello_2.alk").read_text(encoding="utf-8") == 'show "Hello"\n'
    assert cli.main(["write", "say hello", "-o", "say_hello.alk"]) == 1
    assert cli.main(["write", "say hello", "-o", "say_hello.alk", "--force"]) == 0
    assert (tmp_path / "say_hello.alk").read_text(encoding="utf-8") == 'show "Hello"\n'


def test_missing_key_is_explained(monkeypatch):
    from alankar.ai import openrouter
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(AIError, match="OPENROUTER_API_KEY"):
        openrouter.chat([{"role": "user", "content": "hi"}])

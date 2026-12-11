"""`alankar write`, with a pretend AI so the tests need no network or key."""

from pathlib import Path

import pytest

from alankar.ai import AIError, file_name_for, write_program
from alankar.ai.writer import extract_program, system_prompt, unlabelled_shows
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
    for form in ("show {value}", "set {target} to {value}", "{target} is {value}",
                 "ask for {names}", "ask {value} and call it {name}", "add {value} to {target}"):
        assert form in prompt


def test_the_ai_is_taught_maths_and_to_ask_instead_of_inventing_values():
    prompt = system_prompt()
    for maths in ("a plus b", "a divided by b", "the remainder of a divided by b", "a joined with b"):
        assert maths in prompt
    assert "NEVER make up example values" in prompt


def test_a_clean_program_is_accepted_first_time():
    ai = ScriptedAI('```alankar\nshow "Hello"\n```')
    result = write_program("say hello", ask=ai)
    assert result.clean and result.attempts == 1
    assert result.program == 'show "Hello"\n'


def test_mistakes_are_sent_back_in_the_compilers_words_and_fixed():
    ai = ScriptedAI("```\nshow totl\n```", '```alankar\ntotal is 5\nshow "Total: " joined with total\n```')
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


def test_cli_prints_how_to_run_the_program(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("alankar.ai.writer.chat", lambda messages, model: '```\nshow "Hi"\n```')
    monkeypatch.setattr("alankar.tools.cli.shutil.which", lambda name: "alankar" if name == "alankar" else None)
    assert cli.main(["write", "say hi", "-o", "my program.alk"]) == 0
    assert 'To run it:  alankar run "my program.alk"' in capsys.readouterr().err


def test_cli_run_option_runs_the_program(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("alankar.ai.writer.chat", lambda messages, model: '```\nshow 6 times 7\n```')
    ran = []
    monkeypatch.setattr("alankar.tools.cli._run", lambda source, program: ran.append((source, program)) or 0)
    assert cli.main(["write", "show the answer", "--run"]) == 0
    assert ran == [("show 6 times 7\n", Path("show_answer.alk"))]


def test_cli_does_not_run_a_program_with_mistakes(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("alankar.ai.writer.chat", lambda messages, model: "shw 1")
    monkeypatch.setattr("alankar.tools.cli._run", lambda *a: pytest.fail("should not run"))
    assert cli.main(["write", "x", "--run", "--attempts", "1"]) == 1


def test_missing_key_is_explained(monkeypatch):
    from alankar.ai import openrouter
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(AIError, match="OPENROUTER_API_KEY"):
        openrouter.chat([{"role": "user", "content": "hi"}])


def test_the_ai_is_taught_to_label_output_and_use_the_newer_sentences():
    prompt = system_prompt()
    assert 'show "Total: " joined with total' in prompt
    for sentence in ("depending on {value}:", "try to {sentence}; if that fails:", "make sure {value}",
                     "write {value} to the file {file}", "read the file {file} and call it {name}",
                     "wait {value} seconds"):
        assert sentence in prompt
    for value in ("a random whole number from 1 to 6", "x with 2 decimal places", "the number in x",
                  "a person with name"):
        assert value in prompt


def test_a_program_that_shows_bare_numbers_is_sent_back_once_to_be_labelled():
    ai = ScriptedAI("```\ntotal is 5\nshow total\nshow \"done\"\n```",
                    '```\ntotal is 5\nshow "Total: " joined with total\nshow "done"\n```')
    said = []
    result = write_program("add things", ask=ai, progress=said.append)
    assert result.clean and result.attempts == 2
    assert "- show total" in ai.asked[1][-1]["content"]
    assert said == ["Asking the AI to write the program...", "Asking the AI to label what the program shows..."]
    assert result.program == 'total is 5\nshow "Total: " joined with total\nshow "done"\n'


def test_labels_are_asked_for_only_once():
    ai = ScriptedAI("```\nshow 5\n```", "```\nshow 5\n```")
    result = write_program("show five", ask=ai)
    assert result.clean and result.attempts == 2 and result.program == "show 5\n"


def test_unlabelled_shows_are_found_inside_steps_too():
    program = 'x is 3\nif x is 3:\n    show x\nshow "x is " joined with x\nshow x is 3\nshow "label"\n'
    assert unlabelled_shows(program) == ["show x", "show x is 3"]


def test_the_ai_is_taught_the_newest_sentences():
    prompt = system_prompt()
    for sentence in ("use the sentences from {file}", "keep {words} private to this file", "freeze {name}",
                     "{names} are the parts of {value}", "repeat forever:", "a {name} is {value}",
                     "to {words} a {name} with {value}:"):
        assert sentence in prompt
    for value in ("take the first item from queue", "x, or y if nothing", "apply sentence to each x in items",
                  "the kind of x", "'to greet a person with greeting \"Hello\":'", "'to speak a dog:'",
                  "'a shape is a circle with radius, or a square with side'"):
        assert value in prompt


def test_the_ai_is_taught_the_system_and_number_sentences():
    prompt = system_prompt()
    for sentence in ("stop the program with code {value}", "run the program {value} and call it {name}",
                     "get the page at {value}", "keep a record of what happens", "record {value}",
                     "measure how long this takes:", "use exact decimals", "use strict mode", "make the folder {file}",
                     "delete the file {file}"):
        assert sentence in prompt
    for value in ("this folder", "the words typed after the program's name", "the setting PATH from the environment",
                  "x matches the pattern", "the bytes of", "hexadecimal ff", "12 bitwise and 10", "3 plus 4i",
                  "a matrix of (1, 2), (3, 4)", "2 to the power of 100", "'use exact decimals' at the top"):
        assert value in prompt


def test_warnings_are_sent_back_once():
    ai = ScriptedAI("```\ndo this 2 times:\n    stop\n    show \"never\"\n```",
                    "```\ndo this 2 times:\n    show \"once\"\n    stop\n```")
    result = write_program("show once", ask=ai)
    assert result.clean and result.attempts == 2
    assert "Warning: Line 3: 'show \"never\"'. This step can never run" in ai.asked[1][-1]["content"]


def test_the_ai_is_taught_this_batchs_sentences():
    prompt = system_prompt()
    for sentence in ("for each {name} from {value} to {value}:", "{name} is always {value}", "test that {value}",
                     "remember {value}", "remove {value} from {target}", "set {target} for {value} to {value}"):
        assert sentence in prompt
    for value in ("a is in b", "a if condition, otherwise b", "a table of", "a set of", "every score in scores",
                  "count each word in words", "the square root of x", "a new line", "15 March 2024", "x as JSON",
                  "items 2 to 3 of scores", "the whole part of"):
        assert value in prompt
    assert "add a 'test that ...' line" in prompt


def test_the_ai_is_taught_concurrency_the_ai_mocking_and_debugging():
    prompt = system_prompt()
    for sentence in ("give each {value}", "do these at the same time:", "start {sentence}, and meanwhile:",
                     "send {value} to {target}", "ask the ai {value} and call it {name}",
                     "while testing, pretend the file {file} says {value}", "pause here",
                     "show me the value of {value}", "for each {name} in {value}, at the same time:"):
        assert sentence in prompt
    for value in ("a channel", "the next message from", "the average of scores",
                  "apply sentence to each x in items at the same time", "'give each n' instead of 'give back'",
                  "Never mix the two", "OPENROUTER_API_KEY", "only work in 'alankar test'",
                  "Don't add these unless asked to"):
        assert value in prompt

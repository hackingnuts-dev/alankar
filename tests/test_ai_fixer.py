"""Fix with AI (alankar/ai/fixer.py, 'alankar ask-ai fix') and the test run it uses (alankar/tools/probe.py).

The AI here is a script of replies: nothing is sent anywhere, and nothing costs anything."""

import subprocess
import sys
from pathlib import Path

import pytest

from alankar.ai.fixer import fix_program, fix_request, project_files
from alankar.ai.openrouter import AIError
from alankar.tools.install import raylib_installed
from alankar.tools.probe import probe

MISTAKE = 'numbers is a list of 1, 2\nposition is 5\nshow item position of numbers plus\n'
CRASHES = 'numbers is a list of 1, 2\nposition is 5\nshow item position of numbers\n'
WORKS = 'numbers is a list of 1, 2\nposition is 2\nshow item position of numbers\n'


class ScriptedAI:
    """Replies in turn, and keeps every conversation it was sent."""

    def __init__(self, *programs):
        self.replies = [f"Here:\n```alankar\n{p}```" for p in programs]
        self.sent = []

    def __call__(self, messages):
        self.sent.append([dict(m) for m in messages])
        return self.replies[len(self.sent) - 1]


def program_in(tmp_path, source, name="list.alk"):
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return path


def test_the_probe_says_how_a_program_ran(tmp_path):
    crashed = probe(program_in(tmp_path, CRASHES))
    assert not crashed.ok and crashed.built and crashed.code == 1
    assert "There is no item 5: the list has 2 items" in crashed.summary()
    ran = probe(program_in(tmp_path, WORKS))
    assert ran.ok and ran.output.strip() == "2" and "finished without a problem" in ran.summary()
    unbuilt = probe(program_in(tmp_path, MISTAKE))
    assert not unbuilt.built and unbuilt.problems and "the checker found 1 mistake" in unbuilt.summary()


def test_a_program_still_running_when_the_time_is_up_ran_well(tmp_path):
    forever = program_in(tmp_path, 'count is 0\nrepeat forever:\n    add 1 to count\n    wait 0.1 seconds\n')
    ran = probe(forever, seconds=1.5)
    assert ran.ok and ran.code is None and ran.summary() == "It ran for 1.5 s without a problem."


def test_a_question_stops_a_test_run_but_isn_t_a_crash(tmp_path):
    ran = probe(program_in(tmp_path, 'ask "Name?" and call it name\nshow name\n'))
    assert ran.ok and ran.asked and "stopped at a question" in ran.summary()


@pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")
def test_a_game_runs_hidden_for_its_seconds_of_game_time(tmp_path):
    game = program_in(tmp_path, 'create a game window showing "Run", 320 by 200\nevery frame:\n'
                                '    fill the screen with black\n', "game.alk")
    ran = probe(game)
    assert ran.ok and ran.game and ran.summary() == "It ran for 10 s of game time without a problem."
    assert ran.seconds == pytest.approx(10, abs=0.05)


def test_the_ai_is_told_everything_a_person_would_look_at(tmp_path):
    (tmp_path / "hit.wav").write_bytes(b"x" * 2048)
    (tmp_path / "sprites").mkdir()
    (tmp_path / "sprites" / "hero.png").write_bytes(b"x" * 10)
    (tmp_path / "list.exe").write_bytes(b"MZ")          # (built programs aren't the project's files)
    (tmp_path / ".hidden").write_text("x")
    files = project_files(tmp_path)
    assert files == ["hit.wav (sound, 2.0 KB)", "sprites/hero.png (picture, 10 bytes)"]
    said = fix_request(CRASHES, "list.alk", "show the last number", ["Line 3: a mistake"], "1\n2\nLine 3: boom\n",
                       files, ran="It stopped after 0.1 s with exit code 1: Line 3: boom")
    for part in ("Fix this Alankar program (list.alk).", "What it should do: show the last number",
                 f"```alankar\n{CRASHES.rstrip()}\n```", "- Line 3: a mistake", "A test run: It stopped after",
                 "Line 3: boom\n```", "Files in its folder: hit.wav (sound, 2.0 KB); sprites/hero.png",
                 "built-in placeholder sounds (beep, shot, hit, explosion, jump, coin)", "Send the whole corrected"):
        assert part in said, part


def test_it_tries_until_the_checker_passes_and_it_runs(tmp_path):
    path = program_in(tmp_path, MISTAKE)
    ai, said = ScriptedAI(CRASHES, WORKS), []
    result = fix_program(path, MISTAKE, "show the second number", "", ask=ai, progress=said.append)
    assert result.clean and result.ran and result.program == WORKS
    assert [t.said for t in result.tries] == [
        "1 line changed; no mistakes, but it stopped after 0.1 s with exit code 1: Line 3: 'show item position of "
        "numbers'. There is no item 5: the list has 2 items. Check the length first, with 'the length of'."
        .replace("0.1 s", result.tries[0].said.split("after ")[1].split(" s")[0] + " s"),
        "2 lines changed; no mistakes, and it ran and finished without a problem after "
        + result.tries[1].said.split("after ")[1]]
    assert said[0] == "Checking the program and test-running it for 10 seconds..."
    assert said[1] == "As it is: the checker found 1 mistake."
    assert said[2:] == ["Try 1 of 4: asking the AI...", "Try 1: " + result.tries[0].said,
                        "Try 2 of 4: asking the AI...", "Try 2: " + result.tries[1].said]
    first, second = ai.sent
    assert "show item position of numbers plus" in first[1]["content"]         # (the whole program)
    assert "What it should do: show the second number" in first[1]["content"]
    assert "Files in its folder: list.alk" in first[1]["content"]
    assert second[-1]["content"].startswith("That isn't right yet:\n- When it ran: It stopped after")
    assert "There is no item 5" in second[-1]["content"]                       # (the run-time problem goes back)
    assert path.read_text(encoding="utf-8") == MISTAKE                          # (never saved by this)


def test_a_working_program_with_nothing_asked_isn_t_sent(tmp_path):
    ai = ScriptedAI(WORKS)
    result = fix_program(program_in(tmp_path, WORKS), WORKS, "", "", ask=ai)
    assert not result.asked and not ai.sent and result.program == WORKS


def test_without_test_runs_only_the_checker_decides_and_nothing_runs(tmp_path, monkeypatch):
    import alankar.tools.probe as probing
    monkeypatch.setattr(probing, "probe", lambda *a, **k: pytest.fail("it ran"))
    result = fix_program(program_in(tmp_path, MISTAKE), MISTAKE, "", "", ask=ScriptedAI(CRASHES), test_run=False)
    assert result.clean and result.program == CRASHES and result.tries[0].said.endswith("the checker found no mistakes.")


def test_the_tries_run_out_with_what_is_still_wrong(tmp_path):
    result = fix_program(program_in(tmp_path, MISTAKE), MISTAKE, "", "", ask=ScriptedAI(MISTAKE, CRASHES),
                         attempts=2)
    assert not result.ran and result.clean and result.program == CRASHES   # (the checker passes; the run doesn't)
    assert result.problems[0].startswith("When it ran: It stopped after")


def test_an_ai_that_says_it_can_t_is_named(tmp_path):
    ai = ScriptedAI()
    ai.replies = ["CANNOT: Alankar has no sockets yet"]
    with pytest.raises(AIError, match="can't be done in Alankar yet: Alankar has no sockets yet"):
        fix_program(program_in(tmp_path, MISTAKE), MISTAKE, "", "", ask=ai)


def test_the_command_needs_a_saved_program(tmp_path):
    expected, output = tmp_path / "expected.txt", tmp_path / "output.txt"
    expected.write_text("", encoding="utf-8")
    output.write_text("", encoding="utf-8")
    said = subprocess.run([sys.executable, "-m", "alankar.tools.ask_ai", "fix-estimate", "ollama", "llama3.2:3b",
                           str(tmp_path / "nowhere.alk"), str(expected), str(output)], capture_output=True, text=True,
                          timeout=300)
    assert said.returncode == 1 and "Save the program first" in said.stdout

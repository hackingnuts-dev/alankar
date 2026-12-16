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
                                '    fill the screen with black\n'
                                '    draw a rectangle 20 by 20 in red at 100, 100\n', "game.alk")
    ran = probe(game)
    assert ran.ok and ran.game and ran.summary() == "It ran for 10 s of game time without a problem."
    assert ran.seconds == pytest.approx(10, abs=0.05)


@pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")
@pytest.mark.parametrize("steps", ["    fill the screen with sky blue\n",      # (one colour all over)
                                   "    draw a rectangle 20 by 20 in red at 500, 500\n"])   # (outside the window)
def test_a_game_that_draws_nothing_has_a_problem_though_it_didn_t_crash(tmp_path, steps):
    game = program_in(tmp_path, 'create a game window showing "Run", 320 by 200\nevery frame:\n' + steps, "game.alk")
    ran = probe(game)
    assert ran.built and ran.game and ran.blank and not ran.ok
    assert "showed just one colour all over: nothing was drawn on it" in ran.summary()


def test_a_game_may_take_a_minute_of_real_time_for_its_ten_seconds_of_game_time():
    # (0.1.4: 10 s of game time is about 1 s here, but a busy computer once took more than 10 s of real time)
    from alankar.tools import probe as probing
    assert probing.GAME_REAL_SECONDS == 60 and probing.GAME_REAL_TIMES * 30 == 180   # (30 s of a game: 3 minutes)


@pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")
def test_a_game_stuck_inside_a_frame_is_stopped_and_said_to_be_stuck(tmp_path, monkeypatch):
    from alankar.tools import probe as probing
    monkeypatch.setattr(probing, "GAME_REAL_SECONDS", 2.0)   # (not a minute, in a test)
    monkeypatch.setattr(probing, "GAME_REAL_TIMES", 0.0)
    game = program_in(tmp_path, 'create a game window showing "Run", 320 by 200\ncount is 0\nevery frame:\n'
                                '    fill the screen with black\n    repeat forever:\n        add 1 to count\n',
                      "game.alk")
    ran = probe(game)
    assert ran.built and ran.hung and not ran.ok and ran.code is None
    assert ran.summary().startswith("The game didn't finish 10 s of game time within 2 s of real time, so it was "
                                    "stopped: it seems stuck")


@pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")
def test_a_game_that_draws_only_later_is_seen_drawing(tmp_path):
    game = program_in(tmp_path, 'create a game window showing "Run", 320 by 200\nevery frame:\n'
                                '    if the time since the game started is more than 5:\n'
                                '        draw a rectangle 20 by 20 in red at 100, 100\n', "game.alk")
    ran = probe(game)
    assert ran.ok and not ran.blank


@pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")
def test_include_what_the_game_showed_takes_the_hidden_test_run_s_last_frame(tmp_path):
    # (Studio's Fix with AI tick box: 'alankar ask-ai game-picture'; Studio shows it, and sends it only with Send)
    from alankar.ai.pictures import size_of
    from alankar.tools import ask_ai
    game = program_in(tmp_path, 'create a game window showing "Run", 320 by 200\nevery frame:\n'
                                '    fill the screen with black\n'
                                '    draw a rectangle 20 by 20 in red at 100, 100\n', "game.alk")
    said = []
    assert ask_ai.main(["game-picture", str(game), str(tmp_path / "shown.png")], say=said.append) == 0
    assert size_of(tmp_path / "shown.png") == (320, 200, "image/png")
    assert said == ["It ran for 10 s of game time without a problem."]
    said = []   # (a program without a game window: no picture, and why)
    assert ask_ai.main(["game-picture", str(program_in(tmp_path, WORKS)), str(tmp_path / "none.png")],
                       say=said.append) == ask_ai.NOT_A_GAME
    assert "doesn't open a game window" in said[-1] and not (tmp_path / "none.png").exists()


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
                 "built-in placeholder sounds (beep, shot, hit, explosion, jump, coin, powerup)",
                 "Send the whole corrected"):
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
        "1 line changed; no mistakes, and it ran and finished without a problem after "   # (from the best so far)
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


LONG = "".join(f'show "line {n}"\n' for n in range(1, 13)) + ("if 2 is more than 1:\n    show \"yes\" plus\n"
                                                               "show \"the end\"\n")
LONG_FIXED = LONG.replace('show "yes" plus', 'show "yes"')


def test_mistakes_on_a_few_lines_of_a_longer_program_ask_for_just_those_lines(tmp_path):
    # (found with a small model on a 90-line game: asked for the whole program, it rewrote all of it and broke it)
    ai = ScriptedAI()
    ai.replies = ["Here are the lines:\n```alankar\nLine 14: show \"yes\"\n```"]
    result = fix_program(program_in(tmp_path, LONG, "long.alk"), LONG, "", "", ask=ai, test_run=False)
    assert result.clean and result.program == LONG_FIXED   # (its indent kept, every other line as it was)
    asked = ai.sent[0][1]["content"]
    assert "  14|     show \"yes\" plus" in asked and "Send only the corrected lines" in asked
    assert "The mistakes are on line 14;" in asked
    assert result.tries[0].said == "1 line changed; the checker found no mistakes."


def test_alankar_s_own_quick_fixes_come_first_and_may_be_enough(tmp_path):
    from alankar.ai.fixer import apply_quick_fixes
    symbols = 'speed is 0\nif 2 >= 1:\n    change speed to -600\nshow "a - b: " joined with speed\n'
    fixed, count = apply_quick_fixes(symbols)
    assert count == 2 and fixed == ('speed is 0\nif 2 is at least 1:\n    change speed to minus 600\n'
                                    'show "a - b: " joined with speed\n')   # (text in quotes is left as it is)
    ai, said = ScriptedAI(), []
    result = fix_program(program_in(tmp_path, symbols), symbols, "", "", ask=ai, progress=said.append)
    assert result.clean and result.ran and result.without_ai and result.program == fixed and not ai.sent
    assert said[2].startswith("Alankar's own suggestions: 2 changes; no mistakes, and it ran")


def test_what_the_quick_fixes_leave_goes_to_the_ai(tmp_path):
    source = LONG.replace('show "line 3"', 'show 3 - 1')
    ai = ScriptedAI()
    ai.replies = ["```alankar\nLine 14: show \"yes\"\n```"]
    result = fix_program(program_in(tmp_path, source, "long.alk"), source, "", "", ask=ai, test_run=False)
    assert result.clean and not result.without_ai
    assert result.program == LONG_FIXED.replace('show "line 3"', 'show 3 minus 1')
    assert "The mistakes are on line 14;" in ai.sent[0][1]["content"]


def test_right_lines_that_only_looked_wrong_are_put_back(tmp_path):
    # (found with a small model on the game: a mistake on one line made two right lines below look wrong, and it
    # 'fixed' those as well)
    from alankar.ai.fixer import best_lines
    before = 'size is 3\nif size is smaller then 2:\n    show "small"\nshow size\n'
    after = 'size is 3\nif size is less than 2:\n    show "small"\nshow item 1 of size\n'
    assert best_lines(before, after) == 'size is 3\nif size is less than 2:\n    show "small"\nshow size\n'


def test_a_worse_try_is_dropped_and_the_next_starts_again_from_the_best(tmp_path):
    two = MISTAKE + "show numbers plus\n"   # (2 mistakes)
    worse = two + "show minus\nshow plus plus\n"
    ai = ScriptedAI(MISTAKE, worse, CRASHES)
    result = fix_program(program_in(tmp_path, two), two, "", "", ask=ai, attempts=3)
    assert result.tries[1].said.endswith("Not better: the next try starts again from the best so far.")
    assert "show numbers plus" not in ai.sent[2][1]["content"].split("```alankar")[1]   # (try 3 starts from try 1)
    assert result.program == CRASHES and result.improved


def test_when_no_try_is_better_the_program_is_left_as_it_was(tmp_path):
    worse = MISTAKE + "show minus\n"
    result = fix_program(program_in(tmp_path, MISTAKE), MISTAKE, "", "", ask=ScriptedAI(worse, worse), attempts=2,
                         test_run=False)
    assert result.program == MISTAKE and not result.improved and len(result.problems) == 1


def test_the_command_writes_nothing_when_no_try_is_better(tmp_path, monkeypatch):
    from alankar.ai import providers
    from alankar.tools import ask_ai
    path, expected, output, answer = (tmp_path / n for n in ("list.alk", "e.txt", "o.txt", "answer.alk"))
    path.write_text(MISTAKE, encoding="utf-8")
    expected.write_text("", encoding="utf-8")
    output.write_text("", encoding="utf-8")
    monkeypatch.setattr(providers, "chat", lambda *a, **k: f"```alankar\n{MISTAKE}show minus\n```")
    monkeypatch.setattr(ask_ai, "chat", lambda *a, **k: f"```alankar\n{MISTAKE}show minus\n```")
    said = []
    code = ask_ai.main(["fix", "lmstudio", "a-model", str(path), str(expected), str(output), str(answer), "--no-run"],
                       say=said.append)
    assert code == 4 and not answer.exists()
    assert any("None of the 5 tries was better than the program as it was" in line for line in said)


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

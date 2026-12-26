"""The games the AI is shown (alankar/ai/games.py) work: each passes the checker, and each is played here with its
window hidden and keys pressed (needs 'alankar install games'). The games section is in the full guide, and in the
short one only for a game."""

import json
import os
import re
import subprocess

import pytest

from alankar import assets
from alankar.ai import games
from alankar.ai.compact import compact_guide
from alankar.ai.writer import system_prompt
from alankar.compiler import analyse, build
from alankar.tools.install import raylib_installed

needs_raylib = pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")
LEFT, RIGHT, SPACE, X = 263, 262, 32, 88


def program_of(name: str) -> str:
    return next(program for request, program in games.EXAMPLES if name in program)


def play(source, tmp_path, frames, keys, name="game"):
    """The game with its sounds and pictures made, run hidden at 60 frames a second of game time, with a line
    added at the end of each frame that shows the numbers the test looks at."""
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    for used in sorted(set(re.findall(r'"([a-z_]+\.(?:png|wav))"', source))):
        assets.make(used, tmp_path)
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    settings = {"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": str(frames), "ALANKAR_GAME_STEP": str(1 / 60),
                "ALANKAR_GAME_STATS": "1", "ALANKAR_GAME_INPUT": keys}
    return subprocess.run([str(exe)], capture_output=True, timeout=180, cwd=tmp_path,
                          env={**os.environ, **settings})


@pytest.mark.parametrize("request_, program", games.EXAMPLES, ids=["run-and-gun", "catching"])
def test_each_worked_game_passes_the_checker(request_, program):
    analysis = analyse(program)
    assert not analysis.problems, [str(p) for p in analysis.problems]
    assert re.search(r"create a (resizable )?game window", program) and "every frame:" in program


def test_one_worked_game_has_a_resizable_window():
    assert "create a resizable game window" in program_of("Orchard Catch")
    assert "resizable" in games.RULES and "F11" in games.RULES and "switch to full screen" in games.RULES


@needs_raylib
def test_the_run_and_gun_game_runs_jumps_shoots_and_scores(tmp_path):
    source = program_of("Jungle Run") + ('    show "frame " joined with score joined with " " joined with lives '
                                         'joined with " " joined with level joined with " " joined with runner\'s x\n')
    # (right held for a second, a jump, then X pressed every quarter of a second for 15 seconds of game time)
    presses = "; ".join(f"{f}:key {X} down; {f + 2}:key {X} up" for f in range(70, 960, 15))
    keys = f"5:key {RIGHT} down; 65:key {RIGHT} up; 30:key {SPACE} down; 32:key {SPACE} up; {presses}"
    result = play(source, tmp_path, 960, keys)
    assert result.returncode == 0, result.stderr.decode()
    errors = result.stderr.decode()
    assert "missing" not in errors.lower()   # (every sound and picture it uses was there)
    rows = [line.split() for line in result.stdout.decode().splitlines() if line.startswith("frame ")]
    assert len(rows) >= 900
    first, last = rows[0], rows[-1]
    assert float(rows[60][4]) > float(first[4]) + 100          # (it ran right)
    assert int(last[1]) >= 50, last                             # (darts hit beetles: 10 points each)
    stats = json.loads(next(l for l in errors.splitlines() if l.startswith("ALANKAR_GAME_STATS "))
                       .removeprefix("ALANKAR_GAME_STATS "))
    assert stats["frames"] >= 900


@needs_raylib
def test_the_catching_game_catches_coins(tmp_path):
    source = program_of("Orchard Catch") + '    show "frame " joined with caught\n'
    # (the basket goes left and right, over and over, for 20 seconds of game time)
    keys = "; ".join(f"{f}:key {LEFT if (f // 120) % 2 else RIGHT} down; {f + 110}:key "
                     f"{LEFT if (f // 120) % 2 else RIGHT} up" for f in range(1, 1200, 120))
    result = play(source, tmp_path, 1200, keys)
    assert result.returncode == 0, result.stderr.decode()
    caught = [int(line.split()[1]) for line in result.stdout.decode().splitlines() if line.startswith("frame ")]
    assert caught[-1] >= 1


def test_the_full_guide_has_the_games_and_the_short_one_only_for_a_game():
    section = games.games_section()
    assert section in system_prompt()
    assert section in compact_guide("a run-and-gun game where the player jumps and shoots enemies")
    assert "Jungle Run" not in compact_guide("Show the times table for 7.")
    assert "player.png" in section and "hit.wav" in section   # (the built-in assets, by name)


def test_a_game_is_told_from_other_requests():
    for text in ("a platformer where the player jumps", "a shooter with enemies and a score",
                 'create a game window showing "X"\nevery frame:\n    fill the screen with black\n',
                 'create a resizable game window showing "X"\n'):
        assert games.is_game(text), text
    for text in ("Add up the whole numbers from 1 to 100 and show the total.", "Show the times table for 7.",
                 "Ask for three marks and show their average with 2 decimal places."):
        assert not games.is_game(text), text

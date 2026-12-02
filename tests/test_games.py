"""The graphics and games pillar: a game window, its frames, drawing, sprites, input, collisions, sound and physics,
on raylib built into the program. The tests that build and run a game need 'alankar install games'; the others
don't. A game runs here with its window hidden, for a fixed number of frames of a fixed length
(ALANKAR_GAME_FRAMES, ALANKAR_GAME_STEP), so each run is the same."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.tools.install import raylib_installed

needs_raylib = pytest.mark.skipif(not raylib_installed(), reason="raylib isn't installed (alankar install games)")


def play(source, tmp_path, frames=10, step=0.02, env=None, name="game", files=None):
    """Build the game and run it hidden for `frames` frames of `step` seconds; its result, with its output."""
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    for file_name, data in (files or {}).items():
        (tmp_path / file_name).write_bytes(data)
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    settings = {"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": str(frames), "ALANKAR_GAME_STEP": str(step),
                **(env or {})}
    return subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path,
                          env={**os.environ, **settings})


def out(result) -> str:
    return result.stdout.decode("utf-8").replace("\r\n", "\n")


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def stats(result) -> dict:
    line = next(l for l in result.stderr.decode().splitlines() if l.startswith("ALANKAR_GAME_STATS "))
    return json.loads(line.removeprefix("ALANKAR_GAME_STATS "))


WINDOW = 'create a game window showing "Test", 320 by 200\n'


# --- the window and the frames: reading and checking (no raylib needed) --------------------------------------

def test_the_window_and_frame_sentences_are_read():
    analysis = analyse(WINDOW + "every frame:\n    show the time since the last frame\n")
    assert not analysis.problems
    assert [h.event for h in analysis.program.game_handlers] == ["frame"]


@pytest.mark.parametrize("source", [
    "create a game window\n", "create a game window, 640 by 480\n", 'create a game window showing "A"\n',
    'size is 300\ncreate a game window showing "A" joined with "B", size by size plus 20\n',
])
def test_every_way_of_making_a_window(source):
    assert not analyse(source).problems


def test_the_values_have_kinds():
    analysis = analyse(WINDOW + "a is the time since the last frame\nb is the frames per second\n"
                                "c is the screen width\nd is the time since the game started\n")
    assert not analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert kinds == {"a": "decimal number", "b": "whole number", "c": "whole number", "d": "decimal number"}


def test_every_frame_needs_a_window():
    assert "needs a game window" in problem("every frame:\n    show 1\n")


def test_every_frame_is_at_the_left_edge():
    assert "left edge" in problem(WINDOW + "if 1 is 1:\n    every frame:\n        show 1\n")


def test_one_every_frame():
    assert "already steps for this" in problem(WINDOW + "every frame:\n    show 1\nevery frame:\n    show 2\n")


def test_a_window_size_is_a_number():
    assert "needs a number" in problem('create a game window, "big" by 300\n')


def test_frames_after_repeat_forever_never_come():
    assert "would never run" in problem(WINDOW + "repeat forever:\n    show 1\nevery frame:\n    show 2\n")


# --- the window and the frames: running (raylib) -------------------------------------------------------------

@needs_raylib
def test_frames_run_until_the_window_closes(tmp_path):
    result = play(WINDOW + "count is 0\nevery frame:\n    add 1 to count\n    if count is 25:\n"
                           "        show count\n        show the time since the last frame\n"
                           "        show the screen width joined with \" by \" joined with the screen height\n"
                           "        show the time since the game started\n",
                  tmp_path, frames=25, step=0.04)
    assert result.returncode == 0, result.stderr
    assert out(result) == "25\n0.04\n320 by 200\n1\n"


@needs_raylib
def test_closing_the_window_ends_the_frames(tmp_path):
    result = play(WINDOW + "count is 0\nevery frame:\n    add 1 to count\n    show count\n"
                           "    if count is 3:\n        close the game window\n",
                  tmp_path, frames=50)
    assert result.returncode == 0, result.stderr
    assert out(result) == "1\n2\n3\n"


@needs_raylib
def test_steps_after_every_frame_run_first(tmp_path):
    result = play(WINDOW + "every frame:\n    show \"frame\"\n    close the game window\nshow \"set up\"\n",
                  tmp_path)
    assert out(result) == "set up\nframe\n"


@needs_raylib
def test_a_game_is_one_exe_on_the_faster_graphics_card(tmp_path):
    from alankar.bridges.pe import imports
    result = play(WINDOW, tmp_path)
    assert result.returncode == 0, result.stderr
    exe = tmp_path / "game.exe"
    assert not [name for name in imports(exe) if "raylib" in name.lower() or "msvcr" in name.lower()
                or "vcruntime" in name.lower()]
    assert b"NvOptimusEnablement" in exe.read_bytes()  # (exported: laptops then use the NVIDIA card)
    assert exe.stat().st_size < 2_000_000


@needs_raylib
def test_frame_times_can_be_measured(tmp_path):
    result = play(WINDOW + "n is 0\nevery frame:\n    add 1 to n\n", tmp_path, frames=30,
                  env={"ALANKAR_GAME_STATS": "1"})
    measured = stats(result)
    assert measured["frames"] == 29 and measured["frame_mean_ms"] > 0


@needs_raylib
def test_a_second_window_is_a_mistake_when_it_runs(tmp_path):
    result = play(WINDOW + WINDOW, tmp_path)
    assert result.returncode == 1
    assert "one game window" in result.stderr.decode()


@needs_raylib
def test_a_window_with_no_frames_opens_and_closes(tmp_path):
    result = play(WINDOW + 'show "made"\n', tmp_path)
    assert result.returncode == 0 and out(result) == "made\n"


def test_games_are_for_windows_for_now():
    from alankar.compiler import check_source
    from alankar.errors import AlankarError
    from alankar.translator import translate
    with pytest.raises(AlankarError, match="Games can't be built for arduino"):
        translate(check_source(WINDOW), target="arduino")

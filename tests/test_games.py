"""The graphics and games pillar: a game window, its frames, drawing, sprites, input, collisions, sound and physics,
on raylib built into the program. The tests that build and run a game need 'alankar install games'; the others
don't. A game runs here with its window hidden, for a fixed number of frames of a fixed length
(ALANKAR_GAME_FRAMES, ALANKAR_GAME_STEP), so each run is the same."""

import json
import os
import subprocess
import sys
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

@needs_raylib
def test_without_opengl_3_3_a_game_says_what_the_driver_offers_and_what_to_do(tmp_path):
    # (ALANKAR_GAME_TEST_OPENGL: what a driver without it offers, as Windows' basic display driver does)
    result = play(WINDOW + 'every frame:\n    fill the screen with black\n', tmp_path,
                  env={"ALANKAR_GAME_TEST_OPENGL": "1.1|GDI Generic"})
    said = (result.stdout + result.stderr).decode("utf-8", "replace")
    assert result.returncode != 0
    assert ("The game window couldn't be opened: it needs OpenGL 3.3, and this computer's graphics driver offers "
            "only OpenGL 1.1 (GDI Generic). What to do: ") in said
    if sys.platform == "win32":
        assert "install the driver for the graphics card from its maker (NVIDIA, AMD or Intel)" in said
        assert "In a virtual machine, turn on its 3D acceleration; over Remote Desktop" in said
    else:
        assert "update the graphics driver" in said
    assert "'alankar doctor' checks the graphics too." in said
    assert "WGL:" not in said and "GLFW: Error" not in said   # (GLFW's own words aren't shown)
    # (nor raylib's two technical lines before the message, as the 0.1.3 clean-VM pass showed; they are there for
    # someone who asks for everything, with ALANKAR_GAME_LOG)
    assert "GLFW: Failed to initialize Window" not in said and "SYSTEM: Failed to initialize platform" not in said
    assert said.lstrip().startswith("The game window couldn't be opened")
    logged = play(WINDOW + 'every frame:\n    fill the screen with black\n', tmp_path,
                  env={"ALANKAR_GAME_TEST_OPENGL": "1.1|GDI Generic", "ALANKAR_GAME_LOG": "1"})
    said = (logged.stdout + logged.stderr).decode("utf-8", "replace")
    assert "GLFW: Failed to initialize Window" in said and "SYSTEM: Failed to initialize platform" in said


def test_doctor_says_which_opengl_this_computer_offers():
    from alankar.tools import doctor, opengl
    if sys.platform != "win32":
        pytest.skip("asked through WGL: Windows (on Linux, Mesa or the card's driver says, when a window opens)")
    finding = next(f for f in doctor.check_games() if f.what == "OpenGL 3.3")
    offered = opengl.offered()
    assert finding.ok
    if offered and opengl.number(offered[0]) >= (3, 3):
        assert not finding.note and f"OpenGL {offered[0]} ({offered[1]})" in finding.detail
    else:
        assert finding.note and "install the driver for the graphics card" in finding.detail


def test_an_opengl_version_is_read_as_its_number():
    from alankar.tools.opengl import number
    assert number("4.6.0 NVIDIA 591.44") == (4, 6) and number("1.1.0") == (1, 1) and number("") == (0, 0)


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
    result = play(WINDOW, tmp_path)
    assert result.returncode == 0, result.stderr
    exe = tmp_path / "game.exe"
    if sys.platform.startswith("linux"):  # raylib built in: to start, it needs only glibc; it loads libX11 when it
        import re                          # opens its window (GLFW opens OpenGL, X11's other libraries and the sound
        from alankar.understand.program import read_program   # system itself)
        dynamic = subprocess.run(["readelf", "-d", str(exe)], capture_output=True, text=True, check=True).stdout
        needed = re.findall(r"\(NEEDED\)\s+Shared library: \[([^\]]+)\]", dynamic)
        assert not [name for name in needed if "raylib" in name or "glfw" in name or "X11" in name], needed
        assert "libX11.so.6" in read_program(exe).loaded_when_used
        assert exe.stat().st_size < 2_000_000
        return
    from alankar.bridges.pe import imports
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


# --- Linux: raylib built by Zig, on X11 (or Wayland), and a desktop to draw on ---------------------------------

ON_LINUX = sys.platform.startswith("linux")
linux_only = pytest.mark.skipif(not ON_LINUX, reason="about Linux's desktops (X11, Wayland)")


def test_a_game_for_linux_is_built_on_linux(tmp_path):
    """raylib for Linux is linked with glibc and X11 (Linux's own), so from Windows a game can't be built for Linux,
    and says where it can be."""
    if ON_LINUX:
        pytest.skip("this is about building for Linux from Windows")
    from alankar.errors import BuildError
    with pytest.raises(BuildError) as refused:
        build(WINDOW, tmp_path / "game", target="linux")
    assert "can only be built on Linux" in str(refused.value) and "raylib" in str(refused.value)


@needs_raylib
@linux_only
def test_with_no_desktop_a_game_says_so(tmp_path):
    exe = build(WINDOW + 'show "made"\n', tmp_path / "game", path=tmp_path / "game.alk").exe
    settings = {name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY")}
    done = subprocess.run([str(exe)], capture_output=True, timeout=60, env={**settings, "ALANKAR_GAME_FRAMES": "2"})
    assert done.returncode == 1
    assert ("The game window couldn't be opened: there is no desktop to show it on (neither DISPLAY nor "
            "WAYLAND_DISPLAY is set).") in done.stdout.decode() + done.stderr.decode()


@needs_raylib
@linux_only
@pytest.mark.parametrize("wayland", [False, True])
def test_x11_is_chosen_and_wayland_works_too(tmp_path, wayland):
    """Where there is an X server (every Wayland desktop has XWayland), windows are X11 ones; ALANKAR_WAYLAND=1
    chooses Wayland, and drawing is the same."""
    from alankar.bridges.games import _with_wayland
    if wayland and not (os.environ.get("WAYLAND_DISPLAY") and _with_wayland()):
        pytest.skip("no Wayland desktop here (or raylib was built without Wayland's headers)")
    result = play(WINDOW + "every frame:\n    fill the screen with sky blue\n"
                           "    draw a rectangle 100 by 50 in dark green at 10, 10\n", tmp_path, frames=3,
                  env={"ALANKAR_GAME_SCREENSHOT": "shot.png", "ALANKAR_GAME_LOG": "1",
                       **({"ALANKAR_WAYLAND": "1"} if wayland else {})})
    assert result.returncode == 0, result.stderr.decode()
    assert f"(GLFW - {'Wayland' if wayland else 'X11'})" in result.stderr.decode()
    shot = Picture(tmp_path / "shot.png")
    assert near(shot.at(5, 190), (102, 191, 255)) and near(shot.at(60, 35), (0, 117, 44))


# --- drawing --------------------------------------------------------------------------------------------------

from game_pictures import Picture, near, png  # noqa: E402

TILE = png(8, 8, lambda x, y: (255, 0, 0, 255) if x < 4 else (0, 0, 255, 255))


def screenshot(source, tmp_path, files=None, frames=3) -> Picture:
    result = play(source, tmp_path, frames=frames, files=files, env={"ALANKAR_GAME_SCREENSHOT": "shot.png"})
    assert result.returncode == 0, result.stderr.decode()
    return Picture(tmp_path / "shot.png")


@needs_raylib
def test_a_hidden_game_s_frames_are_read_back_and_the_drawing_check_counts_them(tmp_path):
    # (a hidden window's own pixels may read back as nothing: its frames are drawn on a picture first, and read
    # from that; the drawing check looks at the first frame, one each second, and the last)
    result = play(WINDOW + "every frame:\n    draw a rectangle 50 by 40 in red at 10, 20\n", tmp_path, frames=130,
                  step=1 / 60, env={"ALANKAR_GAME_SCREENSHOT": "shot.png", "ALANKAR_GAME_STATS": "1",
                                    "ALANKAR_GAME_CHECK_DRAWN": "1"})
    assert result.returncode == 0, result.stderr.decode()
    assert {k: stats(result)[k] for k in ("looked_at", "drawn")} == {"looked_at": 4, "drawn": 4}   # 1, 61, 121, 130
    shot = Picture(tmp_path / "shot.png")
    assert (shot.width, shot.height) == (320, 200)
    assert near(shot.at(30, 40), (230, 41, 55)) and near(shot.at(200, 150), (0, 0, 0))   # (the right way up)
    blank = play(WINDOW + "every frame:\n    fill the screen with gold\n", tmp_path, frames=70, step=1 / 60,
                 env={"ALANKAR_GAME_STATS": "1", "ALANKAR_GAME_CHECK_DRAWN": "1"}, name="blank")
    assert {k: stats(blank)[k] for k in ("looked_at", "drawn")} == {"looked_at": 3, "drawn": 0}   # 1, 61, 70


@needs_raylib
def test_shapes_text_and_pictures_are_drawn(tmp_path):
    shot = screenshot(WINDOW + "every frame:\n"
                               "    fill the screen with sky blue\n"
                               "    draw a rectangle 100 by 50 in dark green at 10, 10\n"
                               "    draw a circle of radius 20 in gold at 200, 50\n"
                               "    draw text \"Score: \" joined with 10 in white at 10, 120, size 30\n"
                               "    draw the picture \"tile.png\" at 150, 150\n"
                               "    draw the picture \"tile.png\" at 250, 150, 40 by 40\n"
                               "    draw a rectangle 10 by 10 in \"#FF00FF\" at 300, 0\n"
                               "    draw a rectangle 10 by 10 in the colour 0, 0, 0 at 300, 20\n"
                               "    draw a line from 0, 100 to 319, 100 in red\n",
                      tmp_path, files={"tile.png": TILE})
    assert (shot.width, shot.height) == (320, 200)
    assert near(shot.at(5, 190), (102, 191, 255))            # the sky
    assert near(shot.at(60, 35), (0, 117, 44))               # the rectangle
    assert near(shot.at(200, 50), (255, 203, 0))             # the middle of the circle
    assert near(shot.at(200, 25), (102, 191, 255))           # just outside it
    assert near(shot.at(151, 152), (255, 0, 0)) and near(shot.at(156, 152), (0, 0, 255))  # 8 by 8
    assert near(shot.at(255, 170), (255, 0, 0)) and near(shot.at(285, 170), (0, 0, 255))  # stretched to 40
    assert near(shot.at(305, 5), (255, 0, 255)) and near(shot.at(305, 25), (0, 0, 0))
    assert near(shot.at(160, 100), (230, 41, 55), by=40)     # the line
    white = sum(near(shot.at(x, y), (255, 255, 255), by=30) for x in range(10, 150) for y in range(120, 160))
    assert white > 100                                       # the text


@needs_raylib
def test_later_drawing_goes_on_top(tmp_path):
    shot = screenshot(WINDOW + "every frame:\n    draw a rectangle 50 by 50 in red at 0, 0\n"
                               "    draw a rectangle 50 by 50 in blue at 25, 25\n", tmp_path)
    assert near(shot.at(10, 10), (230, 41, 55)) and near(shot.at(40, 40), (0, 121, 241))
    assert near(shot.at(100, 100), (0, 0, 0))                # (each frame starts black)


@needs_raylib
def test_colours_can_be_names_kept_as_text(tmp_path):
    shot = screenshot(WINDOW + 'shade is "Dark Green"\nother is the colour gold\n'
                               "every frame:\n    fill the screen with shade\n"
                               "    draw a rectangle 10 by 10 in other at 0, 0\n", tmp_path)
    assert near(shot.at(100, 100), (0, 117, 44)) and near(shot.at(5, 5), (255, 203, 0))


@needs_raylib
def test_colour_values(tmp_path):
    result = play(WINDOW + "show the colour 255, 136, 0\nshow the colour sky blue\n", tmp_path)
    assert out(result) == "#FF8800\nsky blue\n"


def test_colour_words_are_known():
    assert "I don't know the colour 'sky purple'" in problem(WINDOW + "every frame:\n"
                                                                      "    fill the screen with sky purple\n")


def test_a_colour_is_words_or_text():
    assert "needs a colour here, but '5' is a whole number" in problem(
        WINDOW + "every frame:\n    draw a circle of radius 5 in 5 at 1, 1\n")


def test_sizes_and_places_are_numbers():
    assert "needs a number here" in problem(WINDOW + 'every frame:\n    draw a circle of radius "big" in red at 1, 1\n')


def test_a_picture_is_looked_for_before_building_and_a_missing_one_is_a_warning(tmp_path):
    program = tmp_path / "game.alk"
    source = WINDOW + 'every frame:\n    draw the picture "missing.png" at 0, 0\n'
    program.write_text(source, encoding="utf-8")
    analysis = analyse(source, path=program)
    assert not analysis.problems   # (0.1.2: the game runs without it; before, it couldn't be built)
    said = str(analysis.warnings[0])
    # (0.1.4: in plain words, with what to do in Studio and in a terminal)
    assert "missing.png isn't in your game's folder; Alankar can make one for you." in said
    assert "Until this one is there, the game runs without it (the picture shows as a magenta and black check)" in said
    assert ("To make one: in Alankar Studio, press \"Create the missing pictures and sounds\"; in a terminal, "
            "alankar assets make \"missing.png\".") in said
    assert "I can't find" not in said


@needs_raylib
def test_drawing_is_done_in_a_frame(tmp_path):
    result = play(WINDOW + "draw a circle of radius 5 in red at 1, 1\n", tmp_path)
    assert result.returncode == 1
    assert "goes under 'every frame:'" in result.stderr.decode() + out(result)


@needs_raylib
def test_text_that_isnt_a_colour_stops_the_game(tmp_path):
    result = play(WINDOW + 'every frame:\n    fill the screen with "plaid"\n', tmp_path)
    assert result.returncode == 1
    assert "\"plaid\" isn't a colour" in result.stderr.decode() + out(result)


@needs_raylib
def test_a_colour_from_numbers_is_from_0_to_255(tmp_path):
    result = play(WINDOW + "show the colour 300, 0, 0\n", tmp_path)
    assert result.returncode == 1 and "but one of them is 300" in result.stderr.decode() + out(result)


def test_the_bridge_knows_the_same_colours():
    import re
    from alankar.bridges.games.pillar import COLOURS
    bridge = (Path(__file__).parent.parent / "alankar/bridges/games/games_bridge.c").read_text(encoding="utf-8")
    table = bridge[bridge.index("named[] = {"):]
    table = table[:table.index("};")]
    found = {name: tuple(int(n) for n in rgb) for name, *rgb in
             re.findall(r'\{"([a-z ]+)", (\d+), (\d+), (\d+)\}', table)}
    assert found == COLOURS


def test_programs_without_a_game_can_teach_draw_and_fill():
    source = ("to draw a number:\n    show number\nto fill a list:\n    add 1 to the end of list\n"
              "draw 3\nscores is a list of 5\nfill scores\nshow scores\n")
    assert not analyse(source).problems


def test_a_game_keeps_draw_for_itself():
    assert "'draw' already starts one of Alankar's own sentences" in problem(
        WINDOW + "to draw a star:\n    show \"*\"\n")


# --- sprites and animation ---------------------------------------------------------------------------------

STRIP = png(30, 10, lambda x, y: [(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255)][x // 10])
HALVES = png(20, 10, lambda x, y: (255, 0, 0, 255) if x < 10 else (0, 0, 255, 255))


@needs_raylib
def test_a_sprite_is_a_record_with_a_place_size_and_speed(tmp_path):
    result = play(WINDOW + 'hero is a sprite from "halves.png" at 10, 20\n'
                           "change hero's x speed to 120\nadd 1 to hero's y speed\n"
                           "show hero's x joined with \",\" joined with hero's y\n"
                           "show hero's width joined with \" by \" joined with hero's height\n"
                           "show hero's x speed joined with \" \" joined with hero's y speed\n"
                           "show hero's picture\nshow hero's hidden\n"
                           "box is a sprite 40 by 30 in gold at 5, 6\nshow box's colour\nshow box's picture is \"\"\n",
                  tmp_path, files={"halves.png": HALVES})
    assert result.returncode == 0, result.stderr.decode()
    assert out(result) == "10,20\n20 by 10\n120 1\nhalves.png\nno\ngold\nyes\n"


@needs_raylib
def test_sprites_are_drawn_where_they_are(tmp_path):
    shot = screenshot(WINDOW + 'hero is a sprite from "halves.png" at 10, 20\n'
                               "box is a sprite 40 by 30 in gold at 100, 100\n"
                               "every frame:\n    change hero's x to 50\n    draw hero\n    draw box\n",
                      tmp_path, files={"halves.png": HALVES})
    assert near(shot.at(52, 25), (255, 0, 0)) and near(shot.at(67, 25), (0, 0, 255))
    assert near(shot.at(15, 25), (0, 0, 0))                   # (not where it started)
    assert near(shot.at(120, 115), (255, 203, 0)) and near(shot.at(145, 115), (0, 0, 0))


@needs_raylib
def test_a_sprite_can_be_any_size(tmp_path):
    shot = screenshot(WINDOW + 'hero is a sprite from "halves.png" at 0, 0\n'
                               "change hero's width to 100\nchange hero's height to 50\n"
                               "every frame:\n    draw hero\n", tmp_path, files={"halves.png": HALVES})
    assert near(shot.at(40, 40), (255, 0, 0)) and near(shot.at(60, 40), (0, 0, 255))


@needs_raylib
def test_a_sprite_faces_left_mirrored(tmp_path):
    shot = screenshot(WINDOW + 'hero is a sprite from "halves.png" at 0, 0\nface hero left\n'
                               "every frame:\n    draw hero\n", tmp_path, files={"halves.png": HALVES})
    assert near(shot.at(3, 5), (0, 0, 255)) and near(shot.at(17, 5), (255, 0, 0))
    result = play(WINDOW + 'hero is a sprite from "halves.png" at 0, 0\nface hero left\nshow hero\'s flipped\n'
                           "face hero right\nshow hero's flipped\n", tmp_path, files={"halves.png": HALVES})
    assert out(result) == "yes\nno\n"


@needs_raylib
def test_sprites_with_several_pictures_are_animated(tmp_path):
    source = (WINDOW + 'runner is a sprite from "strip.png" with 3 pictures at 0, 0\n'
              "show runner's width joined with \" \" joined with runner's pictures\n"
              "every frame:\n    animate runner at 10 pictures a second\n    draw runner\n"
              "    show runner's frame\n")
    result = play(source, tmp_path, frames=8, step=0.03, files={"strip.png": STRIP})
    # 0.03 seconds a frame, 0.1 seconds a picture: pictures 1, 2, 3, then 1 again
    assert out(result) == "10 3\n1\n1\n1\n2\n2\n2\n3\n3\n"
    shot = screenshot(source, tmp_path, frames=5, files={"strip.png": STRIP})  # (0.02 a frame: picture 2)
    assert near(shot.at(5, 5), (0, 255, 0))


@needs_raylib
def test_hidden_sprites_arent_drawn(tmp_path):
    shot = screenshot(WINDOW + "a is a sprite 20 by 20 in red at 0, 0\nb is a sprite 20 by 20 in blue at 50, 0\n"
                               "hide a\nevery frame:\n    draw a\n    draw b\n", tmp_path)
    assert near(shot.at(10, 10), (0, 0, 0)) and near(shot.at(60, 10), (0, 121, 241))
    result = play(WINDOW + "a is a sprite 20 by 20 in red at 0, 0\nhide a\nshow a's hidden\n"
                           "change a's hidden to no\nshow a's hidden\n", tmp_path)
    assert out(result) == "yes\nno\n"


@needs_raylib
def test_lists_of_sprites(tmp_path):
    shot = screenshot(WINDOW + "coins is an empty list\n"
                               "for each x in a list of 10, 50, 90:\n"
                               "    add a sprite 10 by 10 in gold at x, 100 to the end of coins\n"
                               "every frame:\n    for each coin in coins:\n        if coin's x is 50:\n"
                               "            hide coin\n    draw coins\n", tmp_path)
    assert near(shot.at(15, 105), (255, 203, 0)) and near(shot.at(95, 105), (255, 203, 0))
    assert near(shot.at(55, 105), (0, 0, 0))                  # (hidden where it is kept, in the list)


def test_sprite_sentences_need_sprites():
    assert "needs a sprite, or a list of sprites" in problem(WINDOW + "every frame:\n    draw 5\n")
    assert "needs a sprite, or a list of sprites" in problem(WINDOW + "hide \"coin\"\n")


def test_a_sprite_is_written_like_this():
    assert "I can't read this sprite" in problem(WINDOW + "hero is a sprite 40 by 40 at 1, 1\n")


def test_a_sprites_picture_is_found_before_building(tmp_path):
    program = tmp_path / "game.alk"
    source = WINDOW + 'hero is a sprite from "nobody.png" at 0, 0\n'
    program.write_text(source, encoding="utf-8")
    analysis = analyse(source, path=program)
    assert not analysis.problems
    assert "nobody.png isn't in your game's folder" in str(analysis.warnings[0])


def test_x_speed_is_one_field():
    from alankar.reader.lexer import read_line
    words = [t.value for t in read_line(1, "change hero's x speed to hero's y speed").tokens]
    assert words == ["change", "hero", "'s", "x speed", "to", "hero", "'s", "y speed"]
    assert [t.value for t in read_line(1, "x speed is 4").tokens] == ["x", "speed", "is", 4]


def test_games_use_ordinary_decimals():
    assert "can't be used with exact decimals" in problem("use exact decimals\n" + WINDOW)


def test_sprite_is_a_kind_only_in_games():
    assert not analyse('sprite is "elf"\nshow sprite\n').problems


# --- keys, the mouse and controllers ---------------------------------------------------------------------------

def test_key_handlers_are_read():
    analysis = analyse(WINDOW + "when the space key is pressed:\n    show 1\nwhen the left key is released:\n"
                                "    show 2\nwhen the mouse is clicked:\n    show 3\n"
                                "when the controller's a button is pressed:\n    show 4\n"
                                "when the page up key is pressed:\n    show 5\n")
    assert not analysis.problems
    assert [(h.event, h.value and h.value.value) for h in analysis.program.game_handlers] == [
        ("key pressed", 32), ("key released", 263), ("mouse clicked", None), ("button pressed", 7),
        ("key pressed", 266)]


def test_keys_are_known():
    assert "I don't know the key 'spacebar'" in problem(WINDOW + "when the spacebar key is pressed:\n    show 1\n")
    assert "I don't know the button 'z'" in problem(WINDOW + "when the controller's z button is pressed:\n"
                                                             "    show 1\n")


def test_one_set_of_steps_for_each_key():
    assert "already steps for this" in problem(WINDOW + "when the a key is pressed:\n    show 1\n"
                                                        "when the a key is pressed:\n    show 2\n")


def test_input_values_have_kinds():
    analysis = analyse(WINDOW + "a is the space key is down\nb is the mouse x\nc is the mouse is down\n"
                                "d is the controller's left stick x\ne is the controller's start button is down\n"
                                "f is the 7 key is up\n")
    assert not analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert kinds == {"a": "yes or no", "b": "whole number", "c": "yes or no", "d": "decimal number",
                     "e": "yes or no", "f": "yes or no"}


def test_keys_need_a_game_window():
    assert "needs a game window" in problem("when the space key is pressed:\n    show 1\n")


@needs_raylib
def test_keys_pressed_and_released_run_their_steps_once(tmp_path):
    source = (WINDOW + "when the space key is pressed:\n    show \"jump \" joined with the time since the game started\n"
              "when the space key is released:\n    show \"let go\"\n"
              "every frame:\n    if the space key is down:\n        show \"down\"\n")
    result = play(source, tmp_path, frames=6, step=0.1, env={"ALANKAR_GAME_INPUT": "2:key 32 down; 4:key 32 up"})
    assert result.returncode == 0, result.stderr.decode()
    assert out(result) == "jump 0.2\ndown\ndown\nlet go\n"


@needs_raylib
def test_shift_is_either_shift(tmp_path):
    result = play(WINDOW + "every frame:\n    if the shift key is down:\n        show \"shift\"\n", tmp_path,
                  frames=3, env={"ALANKAR_GAME_INPUT": "2:key 344 down; 3:key 344 up"})
    assert out(result) == "shift\n"


@needs_raylib
def test_the_mouse(tmp_path):
    source = (WINDOW + "when the mouse is clicked:\n    show \"click at \" joined with the mouse x joined with \",\" "
              "joined with the mouse y\nevery frame:\n    if the mouse is down:\n        show \"held\"\n")
    result = play(source, tmp_path, frames=5,
                  env={"ALANKAR_GAME_INPUT": "1:mouse 100 50; 2:mouse down; 4:mouse up"})
    assert out(result) == "click at 100,50\nheld\nheld\n"


@needs_raylib
def test_a_controller(tmp_path):
    source = (WINDOW + "when the controller's a button is pressed:\n    show \"a\"\n"
              "every frame:\n    if the controller's b button is down:\n        show \"b\"\n"
              "    show the controller's left stick x\n")
    result = play(source, tmp_path, frames=3,
                  env={"ALANKAR_GAME_INPUT": "1:stick 0 0.05; 2:button 7 down; 2:stick 0 -0.5; 3:button 6 down"})
    assert out(result) == "0\na\n-0.5\nb\n-0.5\n"


@needs_raylib
def test_escape_closes_a_game_that_doesnt_use_it(tmp_path):
    escape = {"ALANKAR_GAME_INPUT": "3:key 256 down"}
    result = play(WINDOW + "every frame:\n    show 1\n", tmp_path, frames=10, env=escape)
    assert result.returncode == 0 and out(result) == "1\n1\n"
    result = play(WINDOW + "when the escape key is pressed:\n    show \"paused\"\nn is 0\nevery frame:\n"
                           "    add 1 to n\n", tmp_path, frames=10, env=escape)
    assert out(result) == "paused\n"


# --- resizable and full-screen windows (0.1.5) -------------------------------------------------------------------

from alankar.tools import opengl  # noqa: E402

# (a game test whose game isn't written in the test itself isn't always told from others by tests/conftest.py, so
# these say for themselves that they need OpenGL 3.3)
needs_opengl = pytest.mark.skipif(sys.platform == "win32" and not opengl.has_33(),
                                  reason="this computer's graphics don't do OpenGL 3.3, so no game window opens")
RESIZABLE = 'create a resizable game window showing "Test", 320 by 200\n'
# (sky blue all over, and a red box in the top-left corner: where the game is in a window, and which way up)
SCENE = "every frame:\n    fill the screen with sky blue\n    draw a rectangle 40 by 20 in red at 0, 0\n"
SKY, RED, BLACK = (102, 191, 255), (230, 41, 55), (0, 0, 0)


def test_a_resizable_window_is_read():
    for source in (RESIZABLE, "create a resizable game window\n", "create a resizable game window, 640 by 480\n",
                   'create a resizable game window showing "A"\n'):
        analysis = analyse(source)
        assert not analysis.problems, source
        step = analysis.program.sentences[0]
        assert step.op == "window" and step.values[3].value is True
    assert analyse(WINDOW).program.sentences[0].values[3].value is False


def test_full_screen_is_read_and_needs_a_window():
    analysis = analyse(WINDOW + "switch to full screen\nevery frame:\n    leave full screen\n")
    assert not analysis.problems
    assert [(s.op, s.values[0].value) for s in analysis.program.sentences[1:2]] == [("full screen", True)]
    assert [(s.op, s.values[0].value) for s in analysis.program.game_handlers[0].body] == [("full screen", False)]
    said = problem("switch to full screen\n")
    assert "'switch to full screen' needs a game window, and this program doesn't make one." in said
    assert "create a resizable game window" in said
    assert "needs a game window" in problem("x is 1\nif x is 1:\n    leave full screen\n")


def test_f11_is_the_game_s_when_it_uses_it():
    from alankar.bridges.games.pillar import F11, uses_key
    assert uses_key(analyse(WINDOW + "when the f11 key is pressed:\n    show 1\n").program.sentences, F11)
    assert not uses_key(analyse(WINDOW + "every frame:\n    show 1\n").program.sentences, F11)


def window_shot(source, tmp_path, script, frames=6, name="game", step=0.02):
    """The whole window as the last frame showed it, black bars and all; and what the game showed. (step=0: frames
    held to 60 a second, so they are real time, as when a window is waited for.)"""
    result = play(source, tmp_path, frames=frames, step=step, name=name,
                  env={"ALANKAR_GAME_WINDOW_SCREENSHOT": f"{name}.png", "ALANKAR_GAME_INPUT": script})
    assert result.returncode == 0, result.stderr.decode()
    return Picture(tmp_path / f"{name}.png"), out(result)


@needs_raylib
@needs_opengl
def test_a_resized_window_shows_the_game_as_big_as_fits_with_bars(tmp_path):
    # 320 by 200 in 1600 by 1200: 5 times as big (1600 by 1000), with bars 100 high above and below
    shot, shown = window_shot(RESIZABLE + SCENE + "    show the screen width joined with \" \" joined with "
                                                  "the screen height\n", tmp_path, "1:resize 1600 1200")
    assert (shot.width, shot.height) == (1600, 1200)
    assert near(shot.at(800, 50), BLACK) and near(shot.at(800, 1150), BLACK)          # (the bars)
    assert near(shot.at(10, 110), RED) and near(shot.at(190, 190), RED)                # (40 by 20, 5 times)
    assert near(shot.at(210, 110), SKY) and near(shot.at(800, 600), SKY) and near(shot.at(1590, 1090), SKY)
    assert set(shown.splitlines()) == {"320 200"}   # (the game keeps its own size)


@needs_raylib
@needs_opengl
def test_a_window_narrower_than_the_game_has_bars_beside_it(tmp_path):
    # 320 by 200 in 400 by 400: as big as it is wide (400 by 250), with bars 75 high
    shot, _ = window_shot(RESIZABLE + SCENE, tmp_path, "1:resize 400 400")
    assert (shot.width, shot.height) == (400, 400)
    assert near(shot.at(200, 30), BLACK) and near(shot.at(200, 370), BLACK)
    assert near(shot.at(5, 80), RED) and near(shot.at(200, 200), SKY)


@needs_raylib
@needs_opengl
def test_the_mouse_is_worked_back_to_the_game_and_a_press_on_a_bar_isnt_a_click(tmp_path):
    source = (RESIZABLE + "when the mouse is clicked:\n    show \"click at \" joined with the mouse x joined with "
              "\",\" joined with the mouse y\nevery frame:\n    if the mouse is down:\n        show \"held\"\n")
    # (frame 3: pressed on the bar above the game, then moved into it while held, let go; frame 7: pressed in it)
    script = ("1:resize 1600 1200; 3:window mouse 800 50; 3:mouse down; 4:window mouse 850 600; 5:mouse up; "
              "7:window mouse 850 600; 7:mouse down; 8:mouse up")
    result = play(source, tmp_path, frames=9, env={"ALANKAR_GAME_INPUT": script})
    assert result.returncode == 0, result.stderr.decode()
    assert out(result) == "click at 170,100\nheld\n"   # ((850 - 0) / 5, (600 - 100) / 5)


@needs_raylib
@needs_opengl
def test_a_window_the_game_s_size_is_drawn_as_before(tmp_path):
    # (not resized: drawn straight in the window, as before 0.1.5; the window shows exactly the game's frame)
    result = play(WINDOW + SCENE + "    draw a circle of radius 30 in gold at 160, 100\n", tmp_path, frames=3,
                  env={"ALANKAR_GAME_WINDOW_SCREENSHOT": "window.png", "ALANKAR_GAME_SCREENSHOT": "frame.png"})
    assert result.returncode == 0, result.stderr.decode()
    window, frame = Picture(tmp_path / "window.png"), Picture(tmp_path / "frame.png")
    assert (window.width, window.height) == (frame.width, frame.height) == (320, 200)
    assert all(window.at(x, y) == frame.at(x, y) for x in range(0, 320, 4) for y in range(0, 200, 4))


# Leaving full screen, the window is back at its own size within 2 seconds: 120 frames at 60 a second, real time.
# (A window system may put it back a little after the game asks: under WSL on Linux, often more than the 3 frames
# of a run with ALANKAR_GAME_STEP, a few milliseconds, that these tests waited before 0.1.5's release.)
BACK_IN_A_WINDOW = 120


@needs_raylib
@needs_opengl
def test_f11_switches_full_screen_on_and_off(tmp_path):
    on, _ = window_shot(WINDOW + SCENE, tmp_path, "2:key 300 down; 3:key 300 up", name="on")
    assert (on.width, on.height) != (320, 200) and on.width >= 640 and on.height >= 400   # (the whole screen)
    assert near(on.at(on.width // 2, on.height // 2), SKY)
    off, _ = window_shot(WINDOW + SCENE, tmp_path, "2:key 300 down; 3:key 300 up; 4:key 300 down; 5:key 300 up",
                         frames=5 + BACK_IN_A_WINDOW, step=0, name="off")
    assert (off.width, off.height) == (320, 200)


@needs_raylib
@needs_opengl
def test_a_game_that_uses_f11_keeps_it(tmp_path):
    shot, shown = window_shot(WINDOW + "when the f11 key is pressed:\n    show \"f11\"\n" + SCENE, tmp_path,
                              "2:key 300 down; 3:key 300 up")
    assert (shot.width, shot.height) == (320, 200) and shown == "f11\n"


@needs_raylib
@needs_opengl
def test_the_program_switches_full_screen_and_leaves_it(tmp_path):
    source = (WINDOW + "switch to full screen\nn is 0\nevery frame:\n    add 1 to n\n    if n is 3:\n"
              "        leave full screen\n" + SCENE.removeprefix("every frame:\n"))
    full, _ = window_shot(source.replace("if n is 3", "if n is 99"), tmp_path, "", frames=4, name="full")
    assert (full.width, full.height) != (320, 200)
    left, _ = window_shot(source, tmp_path, "", frames=3 + BACK_IN_A_WINDOW, step=0, name="left")
    assert (left.width, left.height) == (320, 200)


def test_a_program_can_still_name_things_face_hide_and_draw():
    assert not analyse('face is "smile"\nhide is 3\ndraw is 4\nshow face joined with hide plus draw\n').problems
    assert not analyse(WINDOW + 'face is "smile"\nhide is 3\nshow face joined with hide\n').problems


# --- collisions ------------------------------------------------------------------------------------------------

def test_touches_is_yes_or_no():
    analysis = analyse(WINDOW + "a is a sprite 10 by 10 in red at 0, 0\nb is a sprite 10 by 10 in red at 5, 5\n"
                                "t is a touches b\nm is the mouse is over a\n")
    assert not analysis.problems
    assert str(analysis.names["t"].kind) == "yes or no" and str(analysis.names["m"].kind) == "yes or no"


def test_only_sprites_touch():
    assert "needs a sprite, or a list of sprites" in problem(WINDOW + "a is a sprite 1 by 1 in red at 0, 0\n"
                                                                      "show a touches 5\n")


@needs_raylib
def test_sprites_touch_when_they_overlap(tmp_path):
    source = (WINDOW + "a is a sprite 10 by 10 in red at 0, 0\n"
              "show a touches a sprite 10 by 10 in red at 5, 5\n"       # overlapping
              "show a touches a sprite 10 by 10 in red at 10, 0\n"      # only sharing an edge
              "show a touches a sprite 10 by 10 in red at 30, 30\n"     # apart
              "b is a sprite 10 by 10 in red at 5, 5\nhide b\nshow a touches b\n"  # hidden
              "show a touches a\n")
    result = play(source, tmp_path)
    assert result.returncode == 0, result.stderr.decode()
    assert out(result) == "yes\nno\nno\nno\nno\n"


@needs_raylib
def test_touching_a_list_and_collecting_coins(tmp_path):
    source = (WINDOW + "player is a sprite 20 by 20 in blue at 0, 50\nscore is 0\ncoins is an empty list\n"
              "for each x in a list of 40, 80, 200:\n"
              "    add a sprite 10 by 10 in gold at x, 55 to the end of coins\n"
              "every frame:\n    change player's x to player's x plus 10\n"
              "    for each coin in coins:\n        if player touches coin:\n"
              "            hide coin\n            add 1 to score\n"
              "    if player touches coins:\n        show \"touching\"\n"
              "show \"start\"\n")
    result = play(source, tmp_path, frames=12)
    lines = out(result).splitlines()
    assert lines[0] == "start" and "touching" not in lines   # (each is hidden as soon as it is touched)
    result = play(source.replace("show \"start\"\n", "") + "    if the time since the game started is more than "
                  "0.2:\n        show score\n        close the game window\n", tmp_path, frames=12)
    assert out(result).strip() == "2"


@needs_raylib
def test_the_mouse_is_over(tmp_path):
    source = (WINDOW + "button is a sprite 50 by 20 in grey at 100, 100\n"
              "every frame:\n    show the mouse is over button\n")
    result = play(source, tmp_path, frames=3,
                  env={"ALANKAR_GAME_INPUT": "1:mouse 10 10; 2:mouse 120 110; 3:mouse 150 110"})
    assert out(result) == "no\nyes\nno\n"


# --- sound effects and music ------------------------------------------------------------------------------------

from game_pictures import wav  # noqa: E402


def heard(result) -> list[str]:
    return [line.removeprefix("ALANKAR_GAME_SOUND ") for line in result.stderr.decode().splitlines()
            if line.startswith("ALANKAR_GAME_SOUND ")]


def test_sound_sentences_are_read():
    analysis = analyse(WINDOW + 'play the sound "coin.wav"\nplay the music "theme.wav"\nstop the music\n'
                                "set the volume to 40 percent\n")
    assert not analysis.problems
    assert [s.op for s in analysis.program.sentences[1:]] == ["sound", "music", "stop music", "volume"]


def test_a_sound_is_found_before_building(tmp_path):
    program = tmp_path / "game.alk"
    source = WINDOW + 'play the sound "boing.wav"\n'
    program.write_text(source, encoding="utf-8")
    analysis = analyse(source, path=program)
    assert not analysis.problems
    assert "boing.wav isn't in your game's folder" in str(analysis.warnings[0])
    assert "(playing nothing for it)" in str(analysis.warnings[0])


def test_in_strict_mode_a_missing_sound_is_a_mistake(tmp_path):
    program = tmp_path / "game.alk"
    source = "use strict mode\n" + WINDOW + 'play the sound "boing.wav"\n'
    program.write_text(source, encoding="utf-8")
    assert "boing.wav isn't in your game's folder" in str(analyse(source, path=program).problems[0])


@needs_raylib
def test_a_missing_sound_picture_or_music_is_said_once_and_the_game_carries_on(tmp_path):
    source = (WINDOW + 'play the music "theme.ogg"\nhero is a sprite from "hero.png" at 10, 10\n'
              'every frame:\n    play the sound "boom.wav"\n    draw hero\n    draw the picture "sky.png" at 0, 0\n'
              '    show "frame"\n')
    result = play(source, tmp_path, frames=5, env={"ALANKAR_GAME_SOUNDS": "1",
                                                   "ALANKAR_GAME_SCREENSHOT": str(tmp_path / "shot.png")})
    said = result.stderr.decode()
    assert result.returncode == 0, said
    assert out(result) == "frame\n" * 5   # (every frame ran)
    for what, name in (("music", "theme.ogg"), ("picture", "hero.png"), ("sound", "boom.wav"),
                       ("picture", "sky.png")):
        assert said.count(f"Warning: {name} isn't in your game's folder; Alankar can make one for you.") == 1, said
        assert said.count(f"ALANKAR_GAME_SOUND missing {name}") == 1   # (once, not every frame)
        assert f"the game carries on without this {what}" in said
    assert ('To make one: in Alankar Studio, press "Create the missing pictures and sounds"; in a terminal, alankar '
            'assets make "boom.wav".') in said


@needs_raylib
def test_letter_keys_are_raylib_s_numbers(tmp_path):
    # (they were 97 to 122, which raylib never reports: 'when the x key is pressed:' never ran on a real keyboard)
    from alankar.bridges.games.pillar import KEYS
    assert KEYS["a"] == 65 and KEYS["x"] == 88 and KEYS["z"] == 90
    result = play(WINDOW + 'when the x key is pressed:\n    show "fire"\n', tmp_path, frames=5,
                  env={"ALANKAR_GAME_INPUT": "2:key 88 down; 4:key 88 up"})
    assert out(result) == "fire\n"


def test_the_volume_is_a_number():
    assert "needs a number" in problem(WINDOW + 'set the volume to "loud" percent\n')


def test_stop_and_set_still_mean_what_they_did():
    assert not analyse("for each n from 1 to 3:\n    stop\nvolume is 3\nset volume to 4\n").problems


@needs_raylib
def test_sounds_and_music_are_played(tmp_path):
    source = (WINDOW + 'play the music "theme.wav"\nset the volume to 40 percent\n'
              'when the space key is pressed:\n    play the sound "coin.wav"\n'
              "every frame:\n    if the time since the game started is more than 0.09:\n        stop the music\n"
              "        close the game window\n")
    result = play(source, tmp_path, frames=10, files={"coin.wav": wav(0.05), "theme.wav": wav(1, 440)},
                  env={"ALANKAR_GAME_SOUNDS": "1", "ALANKAR_GAME_INPUT": "2:key 32 down; 3:key 32 up; 4:key 32 down"})
    assert result.returncode == 0, result.stderr.decode()
    assert heard(result) == ["music theme.wav", "volume 40", "sound coin.wav", "sound coin.wav", "stop music"]


@needs_raylib
def test_a_file_that_isnt_a_sound(tmp_path):
    result = play(WINDOW + 'play the sound "notes.wav"\n', tmp_path, files={"notes.wav": b"not a sound at all"})
    said = result.stderr.decode() + out(result)
    if "no sound output" in said:
        pytest.skip("this computer has no sound output, so sounds aren't read")
    assert result.returncode == 1 and "couldn't be read as a sound" in said


@needs_raylib
def test_the_volume_is_from_0_to_100(tmp_path):
    result = play(WINDOW + "set the volume to 150 percent\n", tmp_path)
    assert result.returncode == 1 and "from 0 to 100" in result.stderr.decode() + out(result)


# --- simple physics --------------------------------------------------------------------------------------------

def where(name="s") -> str:
    return (f"    show {name}'s x joined with \",\" joined with {name}'s y joined with \" \" joined with "
            f"{name}'s x speed joined with \",\" joined with {name}'s y speed joined with \" \" joined with "
            f"{name}'s standing\n")


def test_physics_sentences_are_read():
    analysis = analyse(WINDOW + "s is a sprite 10 by 10 in red at 0, 0\nwalls is a list of s\nevery frame:\n"
                                "    apply gravity to s\n    apply gravity of 50 to walls\n    move s\n"
                                "    bounce s off the edges\n    bounce s off walls\n    keep s on the screen\n"
                                "    keep s out of walls\n")
    assert not analysis.problems
    steps = analysis.program.game_handlers[0].body
    assert [s.op for s in steps] == ["gravity", "gravity", "move", "bounce edges", "bounce off", "keep on screen",
                                     "keep out"]
    assert steps[0].values[1].value == 980 and steps[1].values[1].value == 50


def test_keep_still_keeps_a_record():
    assert not analyse("keep a record of what happens\nshow 1\n").problems


@needs_raylib
def test_moving_by_speed(tmp_path):
    result = play(WINDOW + "s is a sprite 10 by 10 in red at 0, 0\nchange s's x speed to 100\n"
                           "change s's y speed to minus 50\nevery frame:\n    move s\n" + where(), tmp_path,
                  frames=2, step=0.1)
    assert out(result) == "10,-5 100,-50 no\n20,-10 100,-50 no\n"


@needs_raylib
def test_gravity(tmp_path):
    result = play(WINDOW + "s is a sprite 10 by 10 in red at 0, 0\nevery frame:\n    apply gravity to s\n"
                           "    move s\n" + where(), tmp_path, frames=2, step=0.1)
    assert out(result) == "0,9.8 0,98 no\n0,29.4 0,196 no\n"


@needs_raylib
def test_bouncing_off_the_edges(tmp_path):
    result = play(WINDOW + "s is a sprite 10 by 10 in red at 305, 100\nchange s's x speed to 100\n"
                           "every frame:\n    move s\n    bounce s off the edges\n" + where(), tmp_path,
                  frames=2, step=0.1)
    assert out(result) == "310,100 -100,0 no\n300,100 -100,0 no\n"


PLATFORM = (WINDOW + "s is a sprite 10 by 10 in red at 50, 0\nfloor is a sprite 200 by 20 in green at 0, 100\n"
            "platforms is a list of floor\n"
            "when the space key is pressed:\n    if s's standing:\n        change s's y speed to minus 300\n"
            "every frame:\n    apply gravity to s\n    move s\n    keep s out of platforms\n")


@needs_raylib
def test_standing_on_a_platform(tmp_path):
    result = play(PLATFORM + where(), tmp_path, frames=40, step=0.02)
    # it falls, lands on the floor's top (y 100 - 10 = 90), and stays there, standing, frame after frame
    lines = out(result).splitlines()
    assert lines[-1] == "50,90 0,0 yes" and lines[-2] == "50,90 0,0 yes", lines[-3:]
    assert lines[0].endswith(" no")


@needs_raylib
def test_jumping_from_a_platform(tmp_path):
    result = play(PLATFORM + where(), tmp_path, frames=40, step=0.02,
                  env={"ALANKAR_GAME_INPUT": "36:key 32 down"})
    lines = out(result).splitlines()
    assert lines[34] == "50,90 0,0 yes"
    y, speed = float(lines[35].split()[0].split(",")[1]), float(lines[35].split()[1].split(",")[1])
    assert y < 90 and speed < 0 and lines[35].endswith(" no")   # off the ground, going up


@needs_raylib
def test_keep_out_of_a_wall_stops_without_bouncing(tmp_path):
    result = play(WINDOW + "s is a sprite 10 by 10 in red at 0, 50\nwall is a sprite 10 by 100 in grey at 15, 0\n"
                           "change s's x speed to 100\nevery frame:\n    move s\n    keep s out of wall\n" + where(),
                  tmp_path, frames=2, step=0.1)
    assert out(result) == "5,50 0,0 no\n5,50 0,0 no\n"


@needs_raylib
def test_bouncing_off_a_paddle(tmp_path):
    result = play(WINDOW + "s is a sprite 10 by 10 in red at 50, 80\npaddle is a sprite 100 by 10 in grey at 0, 95\n"
                           "change s's y speed to 100\nevery frame:\n    move s\n    bounce s off paddle\n" + where(),
                  tmp_path, frames=1, step=0.1)
    assert out(result) == "50,85 0,-100 no\n"


@needs_raylib
def test_keep_on_the_screen_stands_on_the_bottom(tmp_path):
    result = play(WINDOW + "s is a sprite 10 by 10 in red at 0, 185\nchange s's y speed to 200\n"
                           "change s's x speed to minus 50\nevery frame:\n    move s\n    keep s on the screen\n" + where(),
                  tmp_path, frames=1, step=0.1)
    assert out(result) == "0,190 0,0 yes\n"


# --- games in a browser (Node runs the page's code, with a canvas that writes down what is drawn) ------------------

import shutil  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node runs the WebAssembly in these tests")

RUN_GAME_IN_NODE = r"""
const [shim, games, wasm, settingsJson, filesJson] = process.argv.slice(2);
const { run } = require(shim);
const bridge = require(games);
const drawn = [];
const context = new Proxy({}, {
  get: (target, name) => (name in target ? target[name] : (...args) => drawn.push([name, ...args])),
  set: (target, name, value) => { target[name] = value; drawn.push(['set ' + name, value]); return true; },
});
const canvas = { width: 0, height: 0, getContext: () => context,
                 classList: { add: (name) => drawn.push(['class', name]) } };
const files = {};
for (const [name, [width, height]] of Object.entries(JSON.parse(filesJson)))
  files[name] = name.endsWith('.wav') ? { sound: true } : { picture: { width, height, name } };
let now = 0;
run(require('fs').readFileSync(wasm), {
  write: (text, problem) => process.stdout.write(problem ? '!' + text : text),
  ask: () => null,
  games: { bridge, canvas, files, audio: null, settings: JSON.parse(settingsJson),
           frame: () => new Promise((done) => setImmediate(() => done(now += 1000 / 60))) },
}).then((code) => {
  process.stdout.write('exit ' + code + '\n');
  require('fs').writeFileSync(process.argv[7], JSON.stringify(drawn.map((d) => d.map((x) => (x && x.name) || x))));
});
"""


def play_on_the_web(source, tmp_path, frames=10, step=0.02, files=None, script="", sounds=False):
    """Build the game for the web and run its page's code in Node, for `frames` frames; what it showed, and what
    it drew."""
    from alankar.backend.web import build_for_web
    program = tmp_path / "game.alk"
    program.write_text(source, encoding="utf-8")
    for name, data in (files or {}).items():
        (tmp_path / name).write_bytes(data)
    made = build_for_web(source, program)
    sizes = {}
    for name in (files or {}):
        if name.endswith(".png"):
            picture = Picture(tmp_path / name)
            sizes[name] = [picture.width, picture.height]
        else:
            sizes[name] = [0, 0]
    runner = tmp_path / "runner.js"
    runner.write_text(RUN_GAME_IN_NODE, encoding="utf-8")
    settings = {"frames": frames, "step": step, "input": script, "sounds": sounds}
    done = subprocess.run(["node", "--no-warnings", str(runner), str(made.folder / "alankar.js"),
                           str(made.folder / "alankar_games.js"), str(made.wasm), json.dumps(settings),
                           json.dumps(sizes), str(tmp_path / "drawn.json")], capture_output=True, timeout=120)
    shown = done.stdout.decode("utf-8").replace("\r\n", "\n")
    drawn = json.loads((tmp_path / "drawn.json").read_text()) if (tmp_path / "drawn.json").exists() else []
    return shown + done.stderr.decode("utf-8"), drawn, made


@needs_node
def test_a_game_in_a_browser_runs_its_frames(tmp_path):
    shown, drawn, made = play_on_the_web(WINDOW + "count is 0\nevery frame:\n    add 1 to count\n"
                                                  "    if count is 3:\n        show the screen width\n"
                                                  "        show the time since the last frame\n", tmp_path, frames=5)
    assert shown == "320\n0.02\nexit 0\n"
    page = made.page.read_text(encoding="utf-8")
    assert "Click to play" in page and "WebAssembly.Suspending" in page and (made.folder / "alankar_games.js").exists()


@needs_node
def test_drawing_in_a_browser(tmp_path):
    shown, drawn, _ = play_on_the_web(WINDOW + "every frame:\n    fill the screen with sky blue\n"
                                               "    draw a rectangle 10 by 20 in \"#FF8800\" at 3, 4\n"
                                               "    draw text \"Hi\" in white at 5, 6, size 30\n"
                                               "    draw the picture \"tile.png\" at 7, 8\n",
                                      tmp_path, frames=1, files={"tile.png": TILE})
    assert shown == "exit 0\n"
    assert ["set fillStyle", "rgba(102,191,255,1)"] in drawn and ["fillRect", 3, 4, 10, 20] in drawn
    assert ["set fillStyle", "rgba(255,136,0,1)"] in drawn and ["fillText", "Hi", 5, 6] in drawn
    assert ["drawImage", "tile.png", 7, 8, 8, 8] in drawn
    assert ["set font", '30px "Segoe UI", system-ui, sans-serif'] in drawn


@needs_node
def test_a_resizable_window_in_a_browser_fits_the_page(tmp_path):
    shown, drawn, made = play_on_the_web(RESIZABLE + "switch to full screen\nevery frame:\n    leave full screen\n"
                                                     "    show the screen width\n", tmp_path, frames=2)
    assert shown == "320\n320\nexit 0\n"   # (full screen is asked for and waits: no page here; the game's own size)
    assert ["class", "fits"] in drawn
    page = made.page.read_text(encoding="utf-8")
    assert "canvas.fits { width: 100vw; height: 85vh; object-fit: contain; }" in page
    assert "canvas:fullscreen {" in page
    plain, drawn, _ = play_on_the_web(WINDOW + "every frame:\n    show 1\n", tmp_path, frames=1)
    assert plain == "1\nexit 0\n" and ["class", "fits"] not in drawn


@needs_node
def test_sprites_physics_and_collisions_match_windows(tmp_path):
    source = (WINDOW + "s is a sprite 10 by 10 in red at 50, 0\nfloor is a sprite 200 by 20 in green at 0, 100\n"
              "coin is a sprite 10 by 10 in gold at 80, 85\nscore is 0\n"
              "when the space key is pressed:\n    if s's standing:\n        change s's y speed to minus 300\n"
              "every frame:\n    change s's x speed to 0\n    if the right key is down:\n"
              "        change s's x speed to 200\n    apply gravity to s\n    move s\n    keep s out of floor\n"
              "    if s touches coin:\n        hide coin\n        add 1 to score\n"
              "    show s's x joined with \",\" joined with s's y joined with \" \" joined with score\n")
    script = "20:key 262 down; 30:key 32 down; 31:key 32 up; 40:key 262 up"
    web, _, _ = play_on_the_web(source, tmp_path, frames=50, script=script)
    windows = play(source, tmp_path, frames=50, env={"ALANKAR_GAME_INPUT": script}, name="windows")
    assert web == out(windows) + "exit 0\n"
    assert web.splitlines()[-2].endswith(" 1")  # (the coin was collected)


@needs_node
def test_sounds_in_a_browser(tmp_path):
    shown, _, _ = play_on_the_web(WINDOW + 'play the music "theme.wav"\nevery frame:\n    play the sound "coin.wav"\n',
                                  tmp_path, frames=2, files={"coin.wav": wav(0.05), "theme.wav": wav(0.2)}, sounds=True)
    assert shown == ("!ALANKAR_GAME_SOUND music theme.wav\n!ALANKAR_GAME_SOUND sound coin.wav\n"
                     "!ALANKAR_GAME_SOUND sound coin.wav\nexit 0\n")


@needs_node
def test_a_mistake_in_a_browser_game_stops_it_in_plain_english(tmp_path):
    shown, _, _ = play_on_the_web(WINDOW + 'every frame:\n    fill the screen with "plaid"\n', tmp_path)
    assert "\"plaid\" isn't a colour" in shown and shown.endswith("exit 1\n")


def test_the_page_holds_the_files_a_game_names(tmp_path):
    from alankar.backend.web import build_for_web
    source = WINDOW + 'hero is a sprite from "hero.png" at 0, 0\nname is "coin.wav"\nplay the sound name\n'
    program = tmp_path / "game.alk"
    program.write_text(source, encoding="utf-8")
    (tmp_path / "hero.png").write_bytes(TILE)
    made = build_for_web(source, program)
    assert '"hero.png": {"type": "image/png"' in made.page.read_text(encoding="utf-8")
    assert any("only the files a game names as text" in str(w) for w in made.warnings)


@needs_node
@pytest.mark.parametrize("source", [WINDOW + "every frame:\n    show 1\n", 'show "not a game"\n'])
def test_every_script_in_the_page_is_javascript(tmp_path, source):
    import re
    from alankar.backend.web import build_for_web
    program = tmp_path / "page.alk"
    program.write_text(source, encoding="utf-8")
    page = build_for_web(source, program).page.read_text(encoding="utf-8")
    for n, script in enumerate(re.findall(r"<script>(.*?)</script>", page, re.S)):
        (tmp_path / f"script{n}.js").write_text(script, encoding="utf-8")
        checked = subprocess.run(["node", "--check", str(tmp_path / f"script{n}.js")], capture_output=True)
        assert checked.returncode == 0, checked.stderr.decode()


# --- the milestone: Coin Run (examples/coin_run), on Windows and in a browser ------------------------------------

COIN_RUN = Path(__file__).resolve().parents[1] / "examples" / "coin_run"
COIN_RUN_KEYS = "20:key 262 down; 20:key 32 down; 21:key 32 up"  # (once landed, run right and jump onto
# the first platform)


def test_coin_run_reads_cleanly():
    assert not analyse((COIN_RUN / "coin_run.alk").read_text(encoding="utf-8")).problems


@pytest.mark.timing  # (run on its own, after the rest: pytest -m timing)
@needs_raylib
def test_coin_run_plays_at_a_steady_60_frames_a_second(tmp_path):
    """Held to 60 frames a second (frames take 1/60 s, not longer), and even the slowest frames' own work fits in a
    frame. A busy computer can make one run slow, so a run that misses is tried once more before the test fails;
    either way what was measured is said."""
    source = (COIN_RUN / "coin_run.alk").read_text(encoding="utf-8")
    exe = build(source, tmp_path / "coin_run.exe", path=COIN_RUN / "coin_run.alk").exe
    assert sorted(f.name for f in tmp_path.iterdir()) == ["coin_run.exe"]  # (and nothing else beside it)
    shot = tmp_path / "last.png"
    measured = []
    for _ in range(2):
        done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=COIN_RUN,
                              env={**os.environ, "ALANKAR_GAME_FRAMES": "240", "ALANKAR_GAME_STATS": "1",
                                   "ALANKAR_GAME_INPUT": COIN_RUN_KEYS, "ALANKAR_GAME_SCREENSHOT": str(shot)})
        assert done.returncode == 0, done.stderr.decode()
        timing = stats(done)
        measured.append(f"{timing['fps']:.2f} fps, slowest frames' work {timing['work_p99_ms']:.2f} ms")
        if timing["fps"] >= 58 and timing["work_p99_ms"] < 1000 / 60:
            break
    else:
        pytest.fail(f"Coin Run missed 60 frames a second twice (needs at least 58 fps, and each frame's work under "
                    f"16.67 ms): measured {measured[0]}, then {measured[1]}. {timing}")
    print(f"Coin Run measured {measured[-1]}" + (f" (the first try: {measured[0]})" if len(measured) > 1 else ""))
    picture = Picture(shot)
    assert (picture.width, picture.height) == (960, 540)
    assert near(picture.at(500, 20), (102, 191, 255))  # (the sky)


@needs_node
def test_coin_run_in_a_browser(tmp_path):
    from alankar.backend.web import build_for_web
    for made in COIN_RUN.iterdir():  # (a copy, so the example's own folder isn't built into)
        if made.is_file():
            (tmp_path / made.name).write_bytes(made.read_bytes())
    program = tmp_path / "coin_run.alk"
    web = build_for_web(program.read_text(encoding="utf-8"), program)
    assert not web.warnings
    page = web.page.read_text(encoding="utf-8")
    for name in ("hero.png", "coin.png", "cloud.png", "jump.wav", "coin.wav", "music.wav"):
        assert f'"{name}": {{"type": ' in page
    sizes = {name: [Picture(tmp_path / name).width, Picture(tmp_path / name).height] if name.endswith(".png")
             else [0, 0] for name in ("hero.png", "coin.png", "cloud.png", "jump.wav", "coin.wav", "music.wav")}
    runner = tmp_path / "runner.js"
    runner.write_text(RUN_GAME_IN_NODE, encoding="utf-8")
    settings = {"frames": 120, "step": 1 / 60, "input": COIN_RUN_KEYS, "sounds": True}
    done = subprocess.run(["node", "--no-warnings", str(runner), str(web.folder / "alankar.js"),
                           str(web.folder / "alankar_games.js"), str(web.wasm), json.dumps(settings),
                           json.dumps(sizes), str(tmp_path / "drawn.json")], capture_output=True, timeout=120)
    shown = done.stdout.decode("utf-8")
    assert shown.endswith("exit 0\n"), shown + done.stderr.decode()
    assert "!ALANKAR_GAME_SOUND sound jump.wav" in shown and "!ALANKAR_GAME_SOUND sound coin.wav" in shown
    drawn = json.loads((tmp_path / "drawn.json").read_text())
    said = [d[1] for d in drawn if d[0] == "fillText"]
    assert said[-2] == "Coins: 2 of 13" and said[-1] == "60 fps"
    heights = [d[7] for d in drawn if d[:2] == ["drawImage", "hero.png"] and len(d) == 10]
    landed = heights.index(464)  # (it starts in the air, and falls onto the ground)
    assert min(heights[landed:]) < 350  # (then jumps: about 136 pixels up)

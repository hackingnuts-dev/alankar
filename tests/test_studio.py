"""Alankar Studio (alankar/tools/studio.py, studio/windows/studio.c): its words come from the language, it builds
with the Zig that comes with Alankar into a small window program, it runs a program and shows its output, and a
mistake's line in red, and the installer puts it in the Start menu and behind .alk files."""

import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from alankar.reader.values import OPERATOR_JOINING_WORDS
from alankar.tools import studio

ROOT = Path(__file__).resolve().parents[1]
ISS = (ROOT / "installer" / "alankar.iss").read_text(encoding="utf-8")


def test_the_words_coloured_are_the_language_s_own():
    words = studio.sentence_words()
    for word in ("show", "set", "for", "if", "ask", "repeat", "make"):
        assert word in words
    assert all(w == w.lower() and w.isascii() for w in words)
    assert not [w for w in studio.MATHS_WORDS if w not in OPERATOR_JOINING_WORDS]


def test_the_header_is_c_with_the_version():
    header = studio.keywords_header("0.1.1")
    assert 'L"show"' in header and 'L"plus"' in header
    assert header.count("NULL};") == 2
    assert '#define STUDIO_VERSION L"0.1.1"' in header
    assert "#define STUDIO_VERSION_NUMBERS 0,1,1,0" in header
    assert "STUDIO_VERSION_NUMBERS 1,2,0,0" in studio.keywords_header("1.2")


def test_studio_uses_nothing_but_windows_own_parts():
    included = set()
    for name in ("studio.c", "ask_ai.c", "pictures.c", "review.c", "debugger.c", "tabs.c"):
        source = (ROOT / "studio" / "windows" / name).read_text(encoding="utf-8")
        included |= {line.split()[1].strip("<>\"") for line in source.splitlines() if line.startswith("#include")}
    assert included <= {"windows.h", "commctrl.h", "commdlg.h", "richedit.h", "richole.h", "tom.h", "shellapi.h",
                        "shlobj.h", "stdio.h", "stdlib.h", "string.h", "wchar.h", "wctype.h", "math.h", "keywords.h",
                        "wincred.h",   # (Windows Credential Manager, for AI keys)
                        "wincodec.h", "mfapi.h", "mfidl.h", "mfreadwrite.h", "mferror.h",   # (Ask AI's pictures)
                        "ask_ai.c", "pictures.c", "review.c", "debugger.c", "tabs.c"}


def test_the_installer_puts_studio_in_the_start_menu_on_the_desktop_if_asked_and_behind_alk_files():
    assert 'Source: "{#Release}\\alankar-studio.exe"; DestDir: "{app}"' in ISS
    assert 'Name: "{userprograms}\\Alankar Studio"; Filename: "{app}\\alankar-studio.exe"' in ISS
    assert 'IconFilename: "{app}\\alankar.ico"; Comment: "Write and run Alankar programs"' in ISS
    assert 'Name: "desktopicon"; Description: "Put Alankar Studio on the desktop"' in ISS
    assert "Flags: unchecked" in ISS
    assert 'Name: "{userdesktop}\\Alankar Studio"' in ISS and "Tasks: desktopicon" in ISS
    assert 'Subkey: "Software\\Classes\\.alk"; ValueType: string; ValueName: ""; ValueData: "Alankar.Program"' in ISS
    assert 'ValueData: """{app}\\alankar-studio.exe"" ""%1"""' in ISS
    assert "ChangesAssociations=yes" in ISS
    assert "HKLM" not in ISS   # (for the person alone: no administrator rights)


def test_uninstalling_takes_studio_s_settings_away_parent_listed_first():
    # (the uninstaller undoes registry lines from the bottom up: Alankar's key is asked "empty?" after Studio's goes)
    lines = ISS.splitlines()
    parent = lines.index('Root: HKCU; Subkey: "Software\\Alankar"; Flags: uninsdeletekeyifempty')
    studio_key = lines.index('Root: HKCU; Subkey: "Software\\Alankar\\Studio"; Flags: uninsdeletekey')
    assert parent < studio_key


def test_the_finish_page_offers_to_launch_studio_ticked():
    line = next(line for line in ISS.splitlines() if line.startswith('Filename: "{app}\\alankar-studio.exe"'))
    assert 'Description: "Launch Alankar Studio"' in line
    assert "postinstall" in line and "skipifsilent" in line
    assert "unchecked" not in line   # (ticked unless the person unticks it)


def test_a_windows_release_carries_studio():
    release = (ROOT / "alankar" / "tools" / "release.py").read_text(encoding="utf-8")
    assert "build_studio(out / EXE" in release


def test_the_command_says_studio_is_for_windows_elsewhere(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    said = []
    assert studio.main(say=said.append) == 1
    assert "Linux comes next" in said[0]


windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Alankar Studio is for Windows for now")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("ziglang")
    return studio.build(tmp_path_factory.mktemp("studio") / studio.EXE, "0.1.1", say=lambda *a: None)


@windows_only
def test_it_builds_into_a_small_window_program(built):
    data = built.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    assert struct.unpack_from("<H", data, pe + 24 + 68)[0] == 2   # (a window program: no console window)
    assert len(data) < 2 * 1024 * 1024


def run_in_studio(built, tmp_path, name, program, answer=None, how="--test-run"):
    path = tmp_path / name
    path.write_text(program, encoding="utf-8")
    out = tmp_path / (name + ".out")
    env = {**__import__("os").environ, "ALANKAR_STUDIO_PYTHON": sys.executable}
    env.pop("ALANKAR_ASK_SIGNAL", None)   # (Studio sets it itself)
    answering = ["--test-answer", answer] if answer is not None else []
    subprocess.run([str(built), *answering, how, str(path), str(out)], env=env, timeout=300,
                   stdin=subprocess.DEVNULL)
    return out.read_text(encoding="utf-8")


def test_a_program_signals_a_waiting_question_only_when_studio_asks_it_to(tmp_path):
    program = tmp_path / "asks.alk"
    program.write_text('ask "Name?" and call it name\nshow "Hi " joined with name\n', encoding="utf-8")
    plain = {k: v for k, v in __import__("os").environ.items() if k != "ALANKAR_ASK_SIGNAL"}
    for env, expected in ((plain, b"Name? Hi Asha"), ({**plain, "ALANKAR_ASK_SIGNAL": "1"}, b"Name? \x05Hi Asha")):
        ran = subprocess.run([sys.executable, "-m", "alankar.tools.cli", "run", str(program)], input=b"Asha\n",
                             capture_output=True, env=env, cwd=tmp_path, timeout=300)
        assert ran.returncode == 0, ran.stderr
        assert ran.stdout.replace(b"\r\n", b"\n").strip() == expected


@windows_only
def test_a_game_s_output_and_warnings_reach_studio(built, tmp_path, monkeypatch):
    # (a game is a window program: run by 'alankar run' without its output handles, all it showed was lost, in
    # Studio too, and so were its warnings and the reason it stopped)
    from alankar.tools.install import raylib_installed
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    for name, value in (("ALANKAR_GAME_HIDDEN", "1"), ("ALANKAR_GAME_FRAMES", "8"), ("ALANKAR_GAME_STEP", "0.1"),
                        ("ALANKAR_GAME_INPUT", "2:key 88 down; 4:key 88 up")):
        monkeypatch.setenv(name, value)
    seen = run_in_studio(built, tmp_path, "keys.alk", 'create a game window showing "Keys", 200 by 100\n'
                         'when the x key is pressed:\n    show "fire"\n    play the sound "boom.wav"\n'
                         'every frame:\n    fill the screen with black\n')
    assert "fire" in seen, seen
    assert "boom.wav isn't in your game's folder; Alankar can make one for you." in seen   # (the checker's, the game's)
    assert "carries on without this sound" in seen
    assert "exit=0" in seen
    assert "missing_button=1" in seen   # (the Output's "Create the missing pictures and sounds")


@windows_only
def test_create_placeholders_makes_the_missing_sounds_and_pictures(built, tmp_path):
    from alankar import assets
    (tmp_path / "hero.png").write_bytes(b"mine")   # (one that is there is never changed)
    seen = run_in_studio(built, tmp_path, "run.alk", 'create a game window showing "Run", 320 by 200\n'
                         'hero is a sprite from "hero.png" at 10, 10\nevery frame:\n    draw hero\n'
                         '    play the sound "boom.wav"\n    draw the picture "zombie.png" at 0, 0\n',
                         how="--test-placeholders")
    assert "Making placeholders for the files used by run.alk" in seen
    assert "boom.wav" in seen and "zombie.png" in seen
    assert "Done. Press Run to try the game with them" in seen and "exit=0" in seen
    assert (tmp_path / "boom.wav").read_bytes() == assets.data(assets.kind_for("boom.wav", "sound"), ".wav")
    assert (tmp_path / "zombie.png").read_bytes() == assets.data(assets.kind_for("zombie.png", "picture"), ".png")
    assert (tmp_path / "hero.png").read_bytes() == b"mine"


MISSING_GAME = ('create a game window showing "Run", 320 by 200\nhero is a sprite from "player.png" at 10, 10\n'
                'every frame:\n    fill the screen with black\n    draw hero\n    draw the picture "coin.png" at 100, 100'
                '\n    if the time since the game started is more than 0.2:\n        play the sound "jump.wav"\n')


@windows_only
def test_missing_pictures_and_sounds_get_a_button_that_makes_them(built, tmp_path):
    # (0.1.4: a game whose sprites and a sound are missing: the Output says so in plain words and shows "Create the
    # missing pictures and sounds"; pressed, it makes them, and the next run has no warning and no button)
    from alankar import assets
    from alankar.tools.install import raylib_installed
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    program = tmp_path / "run.alk"
    program.write_text(MISSING_GAME, encoding="utf-8")
    shots = os.environ.get("ALANKAR_TEST_SHOTS")
    shot = Path(shots) / "missing-button.bmp" if shots else tmp_path / "missing-button.bmp"
    seen = studio_script(built, tmp_path, f"""open {program}
report opened
key f5
wait-done 1
report first run
screenshot {shot}
missing-button
wait-done 1
report made
key f5
wait-done 1
report second run
quit
""", env={"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": "8", "ALANKAR_GAME_STEP": "0.1"})
    assert "missing_button=0" in seen["opened"]
    first = tab_output(seen["first run"], 1)
    for name in ("player.png", "coin.png", "jump.wav"):
        assert f"{name} isn't in your game's folder; Alankar can make one for you." in first, first
    assert 'press "Create the missing pictures and sounds"' in first
    assert "missing_button=1" in seen["first run"]
    made = tab_output(seen["made"], 1)
    assert "Making placeholders for the files used by run.alk" in made and "Done. Press Run" in made, made
    assert "missing_button=0" in seen["made"]
    for name, what in (("player.png", "picture"), ("coin.png", "picture"), ("jump.wav", "sound")):
        assert (tmp_path / name).read_bytes() == assets.data(assets.kind_for(name, what), Path(name).suffix), name
    second = tab_output(seen["second run"], 1)
    assert "isn't in your game's folder" not in second and "Ran in" in second, second
    assert "missing_button=0" in seen["second run"]
    assert shot.is_file()


@windows_only
def test_the_missing_files_button_stops_a_running_game_first_and_shows_only_for_its_tab(built, tmp_path):
    from alankar.tools.install import raylib_installed
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    from alankar.tools import opengl
    if not opengl.has_33():   # (the game must keep running while the other tab is used)
        pytest.skip("this computer's graphics don't do OpenGL 3.3 (a CI runner or virtual machine), so no game "
                    "window opens")
    program, other = tmp_path / "run.alk", tmp_path / "other.alk"
    program.write_text(MISSING_GAME, encoding="utf-8")
    other.write_text('show "Hello"\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {program}
key f5
wait-missing
open {other}
report other tab
key f5
wait-done 2
report other ran
click 1
report back
missing-button
wait-done 1
report made
quit
""", env={"ALANKAR_GAME_HIDDEN": "1"})   # (no frame limit: the game runs until it is stopped)
    assert "missing_button=0" in seen["other tab"] and "missing_button=0" in seen["other ran"]
    assert "Hello" in tab_output(seen["other ran"], 2)
    assert "missing_button=1" in seen["back"] and tab_lines(seen["back"])[1]["running"] == "1"
    made = tab_output(seen["made"], 1)
    assert "Making placeholders for the files used by run.alk" in made and "Done. Press Run" in made, made
    assert tab_lines(seen["made"])[1]["running"] == "0" and "missing_button=0" in seen["made"]
    assert (tmp_path / "player.png").is_file() and (tmp_path / "jump.wav").is_file()


@windows_only
def test_a_game_with_nothing_missing_shows_no_button(built, tmp_path, monkeypatch):
    from alankar.tools.install import raylib_installed
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    for name, value in (("ALANKAR_GAME_HIDDEN", "1"), ("ALANKAR_GAME_FRAMES", "4")):
        monkeypatch.setenv(name, value)
    seen = run_in_studio(built, tmp_path, "fine.alk", 'create a game window showing "Fine", 200 by 100\n'
                         'every frame:\n    fill the screen with black\n')
    assert "exit=0" in seen and "missing_button=0" in seen


def studio_script(built, tmp_path, script, env=None, name="script"):
    """Runs Studio with a --test-script (tabs.c lists its lines); returns its reports, by their titles."""
    lines, out = tmp_path / f"{name}.txt", tmp_path / f"{name}-report.txt"
    lines.write_text(script, encoding="utf-8")
    env = {**__import__("os").environ, "ALANKAR_STUDIO_PYTHON": sys.executable, **(env or {})}
    env.pop("ALANKAR_ASK_SIGNAL", None)
    subprocess.run([str(built), "--test-script", str(lines), str(out)], env=env, timeout=300,
                   stdin=subprocess.DEVNULL)
    reports = {}
    for part in out.read_text(encoding="utf-8").split("=== ")[1:]:
        title, _, body = part.partition("\n")
        reports[title.strip()] = body
    return reports


def tab_lines(report):
    """Each tab's line in a report: {1: {"label": ..., "changed": "0", ...}}."""
    tabs = {}
    for found in re.finditer(r"^tab (\d+): (.*)$", report, re.M):
        tabs[int(found[1])] = dict(field.split("=", 1) for field in found[2].split(" | "))
    return tabs


def tab_output(report, number):
    return report.split(f"--- output {number}\n", 1)[1].split(f"--- end {number}", 1)[0]


def debugger_seen(report):
    """The shown tab's debugger in a report: its state ({"paused": "1", "line": "4", ...}), what its panel says, and
    its values (each "name | kind | value", then " | was X" or " | new")."""
    state = re.search(r"^debug: (.*)$", report, re.M)[1]
    fields = dict(part.split("=", 1) for part in state.split())
    said = " ".join(report.split("--- explanation\n", 1)[1].split("\n--- values\n", 1)[0].split())
    values = report.split("--- values\n", 1)[1].split("--- end debug", 1)[0].splitlines()
    return fields, said, values


COUNTING = ('total is 0\nask "How many?" and call it count as a whole number\nfor each n from 1 to count:\n'
            '    add n to total\nshow "Total: " joined with total\n')


@windows_only
def test_the_debugger_steps_through_a_program_showing_each_line_explained_and_every_value(built, tmp_path):
    program = tmp_path / "counting.alk"
    program.write_text(COUNTING, encoding="utf-8")
    shots = os.environ.get("ALANKAR_TEST_SHOTS")
    shot = Path(shots) / "debugger-paused.bmp" if shots else tmp_path / "debugger-paused.bmp"
    seen = studio_script(built, tmp_path, f"""open {program}
key ctrl+f5
wait-paused 1
report first line
key f10
wait-paused 2
report second line
key f10
wait-asked 1
answer 2
wait-paused 3
line-number 4
debug-button continue
wait-paused 4
report at the breakpoint
key f5
wait-paused 4
wait-ms 600
screenshot {shot}
report round again
line-number 4
key f5
wait-debug-done
report finished
key f5
wait-asked 1
answer 2
wait-done 1
report run
quit
""")
    # (no breakpoints: it pauses before the first line, the line yellow, the code not to be changed meanwhile)
    state, said, values = debugger_seen(seen["first line"])
    assert state["shown"] == state["active"] == state["paused"] == "1"
    assert state["line"] == state["marked"] == "1" and state["readonly"] == "1" and values == []
    assert "Paused before line 1: total is 0 Puts 0 in total." in said
    assert "It pauses before its first line" in tab_output(seen["first line"], 1)
    state, said, values = debugger_seen(seen["second line"])
    assert state["line"] == "2" and values == ["total | whole number | 0 | new"]
    assert 'Asks "How many?", then waits until you type the answer in the Answer box' in said
    # (a breakpoint, a click on line 4's number; Continue goes on to it)
    state, said, values = debugger_seen(seen["at the breakpoint"])
    assert state["line"] == "4" and state["breakpoints"] == "4"
    assert values == ["total | whole number | 0", "count | whole number | 2", "n | whole number | 1 | new"]
    assert "Adds n to total: total becomes total plus n." in said
    # (round again: what changed in the step says what it was)
    state, said, values = debugger_seen(seen["round again"])
    assert state["line"] == "4" and state["pauses"] == "5" and state["paused"] == "1"
    assert state["step_enabled"] == state["continue_enabled"] == "1"
    assert values == ["total | whole number | 1 | was 0", "count | whole number | 2", "n | whole number | 2 | was 1"]
    assert shot.stat().st_size > 10000
    # (the breakpoint taken away again: it runs to the end; the code can be changed again, the values stay shown)
    state, said, values = debugger_seen(seen["finished"])
    assert state["active"] == state["paused"] == state["readonly"] == "0" and state["shown"] == "1"
    assert state["breakpoints"] == "" and state["marked"] == "0" and state["mistake"] == "0"
    assert "Total: 3" in tab_output(seen["finished"], 1) and "The program finished." in said
    # (Run, F5, runs it as always, and the Debug panel goes)
    state, _, _ = debugger_seen(seen["run"])
    assert state["shown"] == "0" and "Total: 3" in tab_output(seen["run"], 1)
    assert "[" not in seen["run"].split("log=", 1)[1]   # (no script line went wrong)


@windows_only
def test_a_mistake_found_while_debugging_offers_fix_with_ai(built, tmp_path):
    program = tmp_path / "halves.alk"
    program.write_text('cakes is 0\nshow "Each gets " joined with (10 divided by cakes)\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {program}
line-number 2
key ctrl+f5
wait-paused 2
report paused
debug-button continue
wait-debug-done
report stopped
quit
""")
    state, said, values = debugger_seen(seen["paused"])
    assert state["breakpoints"] == "2" and state["line"] == "2" and values == ["cakes | whole number | 0"]
    state, said, _ = debugger_seen(seen["stopped"])
    assert state["mistake"] == "1" and state["fix_shown"] == "1" and state["active"] == "0"
    assert "stopped with a mistake on line 2" in said
    output = tab_output(seen["stopped"], 1)
    assert "Fix with AI can fix it: press Fix with AI... beside the values (or Ctrl+Shift+K)." in output


@windows_only
def test_breakpoints_belong_to_their_tab_and_f9_sets_one_on_the_caret_s_line(built, tmp_path):
    first, second = tmp_path / "first.alk", tmp_path / "second.alk"
    first.write_text('show 1\nshow 2\nshow 3\n', encoding="utf-8")
    second.write_text('show "a"\nshow "b"\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {first}
line-number 3
line-number 2
line-number 3
open {second}
key f9
report second tab
click 1
report first tab
quit
""")
    assert debugger_seen(seen["second tab"])[0]["breakpoints"] == "1"
    assert debugger_seen(seen["first tab"])[0]["breakpoints"] == "2"


@windows_only
def test_breakpoints_move_with_their_lines_when_lines_are_put_in_or_taken_out(built, tmp_path):
    program = tmp_path / "six.alk"
    program.write_text("".join(f"show {n}\n" for n in range(1, 7)), encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {program}
line-number 2
line-number 4
line-number 6
put-in 3 show 2.5|
report a line put in
take-out 1 2
report two lines taken out
put-in 4 |
report a blank line put in
quit
""")
    # (show 4 and show 6 keep theirs wherever they go; show 2's goes with its line)
    assert debugger_seen(seen["a line put in"])[0]["breakpoints"] == "2,5,7"
    assert debugger_seen(seen["two lines taken out"])[0]["breakpoints"] == "3,5"
    assert debugger_seen(seen["a blank line put in"])[0]["breakpoints"] == "3,6"
    assert "[" not in seen["a blank line put in"].split("log=", 1)[1]


@windows_only
def test_each_tab_has_its_own_program_output_and_run(built, tmp_path):
    slow, quick = tmp_path / "slow_count.alk", tmp_path / "quick_sum.alk"
    slow.write_text('show "Slow count starting"\nwait 4 seconds\nshow "Slow count done"\n', encoding="utf-8")
    quick.write_text('set total to 2 plus 3\nshow "Quick sum is " joined with total\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {slow}
open {quick}
click 1
key f5
key ctrl+tab
type note: changed while the other tab runs\r
report edited
key f5
wait-done 2
report quick ran
wait-done 1
report slow ran
key ctrl+t
plus
drag 1 4
middle 3
report moved and closed
key ctrl+tab
type note: not saved\r
save-answer no
key ctrl+w
report closed with a change
key ctrl+shift+tab
report back round
quit
""")
    tabs = tab_lines(seen["edited"])
    # (the slow one runs in tab 1 while tab 2 is edited: the triangle and the dot on their tabs)
    assert tabs[1]["label"] == "▶ slow_count.alk" and tabs[1]["running"] == "1"
    assert tabs[2]["label"] == "quick_sum.alk ●" and tabs[2]["changed"] == "1" and tabs[2]["visible"] == "1"

    report = seen["quick ran"]
    tabs = tab_lines(report)
    assert tabs[1]["running"] == "1", report   # (still running: two runs at once)
    assert "Quick sum is 5" in tab_output(report, 2) and "Quick sum" not in tab_output(report, 1)
    assert tabs[2]["changed"] == "0" and "note: changed while the other tab runs" in quick.read_text()   # (saved)

    report = seen["slow ran"]
    assert "Slow count done" in tab_output(report, 1) and "Slow count" not in tab_output(report, 2)
    assert re.search(r"Built in \d+\.\d+ s · Ran in \d+\.\d+ s", tab_output(report, 1))

    # (Ctrl+T and + made tabs 3 and 4; tab 1 dragged to the end; a middle-click closed the new tab now 3rd)
    tabs = tab_lines(seen["moved and closed"])
    assert [tabs[i]["label"] for i in sorted(tabs)] == ["quick_sum.alk", "New program", "slow_count.alk"]

    # (Ctrl+Tab from the last tab goes round to the first; Ctrl+W asks about its change, and "no" leaves the file)
    report = seen["closed with a change"]
    assert "[asked to save quick_sum.alk: no]" in report
    assert [tab["label"] for tab in tab_lines(report).values()] == ["New program", "slow_count.alk"]
    assert "not saved" not in quick.read_text()
    assert re.search(r"^current=2$", seen["back round"], re.M)


@windows_only
def test_a_tab_closes_from_its_cross_its_right_click_menu_and_the_file_menu(built, tmp_path):
    import os
    import shutil
    files = [tmp_path / f"{name}.alk" for name in ("mango_orchard", "river_count", "star_map", "tide_table")]
    for path in files:
        path.write_text(f'show "{path.stem}"\n', encoding="utf-8")
    shots = {name: tmp_path / f"tabs-{name}.bmp" for name in ("hover", "tab-menu", "file-menu", "after")}
    seen = studio_script(built, tmp_path, "".join(f"open {path}\n" for path in files) + f"""click 2
hover 2
report hovered
screenshot {shots["hover"]}
hover 0
report away
close-box 4
report crossed
click 1
type note: not saved\r
click 2
tab-menu 2 show
wait-ms 700
screenshot-screen {shots["tab-menu"]}
end-menu
wait-ms 300
save-answer cancel
tab-menu 2 others
report others cancelled
file-menu
wait-ms 700
screenshot-screen {shots["file-menu"]}
end-menu
wait-ms 300
save-answer no
menu-command others
report others closed
tab-menu 1 close
report last closed
screenshot {shots["after"]}
quit
""")
    if os.environ.get("ALANKAR_TEST_SHOTS"):   # (to look at them: a folder to copy the pictures to)
        for path in shots.values():
            shutil.copy(path, os.environ["ALANKAR_TEST_SHOTS"])
    labels = lambda report: [tab["label"] for tab in tab_lines(report).values()]   # noqa: E731
    # (the mouse over tab 2's ✕ highlights it; away from it, none is)
    assert re.search(r"^hover_close=2$", seen["hovered"], re.M) and re.search(r"^hover_close=0$", seen["away"], re.M)
    # (a click on tab 4's ✕ closes it, and only it)
    assert labels(seen["crossed"]) == ["mango_orchard.alk", "river_count.alk", "star_map.alk"]
    # (Close other tabs from tab 2's menu: star_map closes; mango_orchard has a change, is asked about, and Cancel
    # stops there, with both left open and nothing saved)
    report = seen["others cancelled"]
    assert "[tab menu: Close tab | Close other tabs] " in report
    assert "[asked to save mango_orchard.alk: cancel]" in report
    assert labels(report) == ["mango_orchard.alk ●", "river_count.alk"]
    assert "note: not saved" not in files[0].read_text(encoding="utf-8")
    # (File > Close other tabs, for the current tab: asked again, "no" closes it without saving)
    report = seen["others closed"]
    assert "[asked to save mango_orchard.alk: no]" in report and labels(report) == ["river_count.alk"]
    assert re.search(r"^current=1$", report, re.M)
    assert "note: not saved" not in files[0].read_text(encoding="utf-8")
    # (one tab left: its menu's Close other tabs is greyed; Close tab leaves a new program, as Ctrl+W does)
    report = seen["last closed"]
    assert "[tab menu: Close tab | Close other tabs (greyed)] " in report and labels(report) == ["New program"]
    for path in shots.values():
        assert path.stat().st_size > 10_000, path


@windows_only
def test_the_ai_s_answer_for_a_tab_that_is_not_shown_waits_to_be_reviewed_there(built, tmp_path):
    first, second = tmp_path / "greeting.alk", tmp_path / "farewell.alk"
    first.write_text('shwo "Hello"\nshow "Middle"\nshow "Bye"\n', encoding="utf-8")
    second.write_text('show "See you"\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {first}
open {second}
ai-answer 1 show "Hello"|show "Middle"|show "Goodbye"|
wait-ms 500
report waiting
click 1
wait-ms 1500
report reviewed
quit
""", env={"ALANKAR_STUDIO_TEST_REVIEW": "some:1"})
    # (the answer came while the second tab was shown: nothing changed in either, and the first tab says it waits)
    waiting = seen["waiting"]
    assert "current=2" in waiting and tab_lines(waiting)[1]["changed"] == "0"
    assert "The AI's answer is ready: its changes are shown when you open this tab." in tab_output(waiting, 1)
    assert "answer is ready" not in tab_output(waiting, 2)
    # (shown: its changes reviewed, and only the ticked one applied)
    reviewed = seen["reviewed"]
    assert "current=1" in reviewed and tab_lines(reviewed)[1]["changed"] == "1"
    assert "Applied 1 of 2 changes; the others were left as they were." in tab_output(reviewed, 1)
    assert tab_lines(reviewed)[2]["changed"] == "0"
    assert int(tab_lines(reviewed)[1]["code_length"]) == len('show "Hello"\rshow "Middle"\rshow "Bye"\r')


@windows_only
def test_a_question_in_a_tab_that_is_not_shown_waits_for_its_answer(built, tmp_path):
    asks, other = tmp_path / "river_quiz.alk", tmp_path / "plain.alk"
    asks.write_text('ask "Which river?" and call it river\nshow "You chose " joined with river\n', encoding="utf-8")
    other.write_text('show "plain"\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {asks}
open {other}
click 1
key f5
click 2
wait-asked 1
report asked
click 1
answer Ganga
wait-done 1
report answered
quit
""")
    tabs = tab_lines(seen["asked"])
    # (its question waits, marked on its tab; the shown tab, and its Answer box, are the other one's)
    assert tabs[1]["label"] == "? river_quiz.alk" and tabs[1]["waiting"] == "1" and tabs[2]["visible"] == "1"
    assert "Which river?" in tab_output(seen["asked"], 1)
    report = seen["answered"]
    assert "You chose Ganga" in tab_output(report, 1) and tab_lines(report)[1]["waiting"] == "0"
    assert "Which river?" not in tab_output(report, 2)


@windows_only
def test_a_question_waits_in_the_answer_box_and_a_wrong_answer_is_asked_again(built, tmp_path):
    # (a producer and a consumer at the same time, after a question; "abc" for a whole number is asked again)
    program = tmp_path / "river_boats.alk"
    program.write_text('ask "How many boats should the builder make?" and call it count as a whole number\n'
                       'make sure count is more than 0\nboats is a channel\n\ndo these at the same time:\n'
                       '    for each n from 1 to count:\n        send n to boats\n'
                       '    for each k from 1 to count:\n        boat is the next message from boats\n'
                       '        show "Boat " joined with boat joined with " sailed"\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {program}
key f5
wait-asked 1
wait-ms 1500
report asked
answer abc
wait-asked 1
report wrong
answer 2
wait-done 1
report done
quit
""")
    report = seen["asked"]
    tabs = tab_lines(report)
    assert re.search(r"^focus=answer$", report, re.M)
    assert tabs[1]["waiting"] == "1" and tabs[1]["running"] == "1"   # (waits, without stopping)
    report = seen["wrong"]
    assert "Please type a whole number, for example 42." in tab_output(report, 1)
    assert tab_lines(report)[1]["running"] == "1" and re.search(r"^focus=answer$", report, re.M)
    report = seen["done"]
    assert "Boat 1 sailed" in tab_output(report, 1) and "Boat 2 sailed" in tab_output(report, 1)
    assert re.search(r"^focus=code$", report, re.M)   # (the Answer box is off: back to the code)


@windows_only
def test_studio_reopens_its_tabs_and_a_second_studio_hands_over_its_file(built, tmp_path):
    import os
    import time
    import winreg
    key = rf"Software\Alankar\StudioTabsTest-{os.getpid()}"
    env = {"ALANKAR_STUDIO_SETTINGS_KEY": key, "ALANKAR_STUDIO_PYTHON": sys.executable}
    first, second, handed = (tmp_path / n for n in ("jungle_run.alk", "river_count.alk", "handed.alk"))
    for path in (first, second, handed):
        path.write_text(f'show "{path.stem}"\n', encoding="utf-8")
    try:
        studio_script(built, tmp_path, f"open {first}\nopen {second}\nclick 1\nreport open\nquit\n", env, "first")
        remembered = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, key), "OpenTabs")[0]
        assert remembered == [str(first), str(second)]

        # (opened again, with a script that waits for a second Studio to hand over a file)
        out = tmp_path / "again-report.txt"
        (tmp_path / "again.txt").write_text("wait-ms 500\nreport came back\nwait-tabs 3\nreport handed\nquit\n",
                                            encoding="utf-8")
        full_env = {**os.environ, **env}
        studio = subprocess.Popen([str(built), "--test-script", str(tmp_path / "again.txt"), str(out)],
                                  env=full_env, stdin=subprocess.DEVNULL)
        try:
            time.sleep(2)
            started = time.perf_counter()
            subprocess.run([str(built), str(handed)], env=full_env, timeout=60, stdin=subprocess.DEVNULL)
            assert time.perf_counter() - started < 5   # (it handed the file over and ended: no second window)
            studio.wait(timeout=120)
        finally:
            if studio.poll() is None:
                studio.kill()
        reports = {part.partition("\n")[0].strip(): part.partition("\n")[2]
                   for part in out.read_text(encoding="utf-8").split("=== ")[1:]}
        tabs = tab_lines(reports["came back"])
        assert [tab["file"] for tab in tabs.values()] == [str(first), str(second)]
        assert tabs[1]["visible"] == "1"   # (the tab that was shown)
        tabs = tab_lines(reports["handed"])
        assert tabs[3]["file"] == str(handed) and tabs[3]["visible"] == "1"
    finally:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass


@windows_only
def test_a_question_puts_the_cursor_in_the_answer_box_and_waits(built, tmp_path):
    # (before, Studio couldn't tell a program was waiting: nothing moved, and the program waited unseen)
    seen = run_in_studio(built, tmp_path, "asks.alk", 'ask "What is your name?" and call it name\n'
                         'ask "How old are you?" and call it age\n'
                         'show "Hello, " joined with name joined with ", " joined with age\n', answer="Asha")
    assert "asked=2" in seen and "answer_focused=2" in seen, seen
    assert "What is your name?" in seen and "Hello, Asha, " in seen
    assert "\x05" not in seen   # (the signal is taken out of what is shown)
    assert "exit=0" in seen


@windows_only
def test_run_shows_what_the_program_shows(built, tmp_path):
    seen = run_in_studio(built, tmp_path, "good.alk", 'note: add up the numbers\nset total to 0\n'
                         'for each number from 1 to 10:\n    set total to total plus number\n'
                         'show "1 to 10 add up to " joined with total\n')
    assert "Running good.alk" in seen
    assert "1 to 10 add up to 55" in seen
    # (building and running apart: "Built in 0.22 s · Ran in 0.14 s")
    assert re.search(r"Built in \d+\.\d+ s · Ran in \d+\.\d+ s", seen), seen
    assert "exit=0" in seen and "mistakes=0" in seen
    assert "keywords_coloured=4" in seen   # set, for, set, show (and not 'note')


@windows_only
def test_a_long_mistake_wraps_in_the_output_and_nothing_is_cut_off(built, tmp_path):
    name = "a_very_long_name_for_the_total_of_everything_counted_so_far_in_this_program"
    seen = run_in_studio(built, tmp_path, "long.alk", f"set {name} to 0\nshow {name} plus {name} plus\n")
    assert "Line 2:" in seen and "mistakes=1" in seen
    shown = int(re.search(r"lines_shown=(\d+)", seen).group(1))
    paragraphs = seen.split("\nexit=")[0].count("\n") + 1
    assert shown > paragraphs   # (the long message takes more than one line on screen)
    assert "lines_cut_off=0" in seen


@windows_only
def test_a_program_s_speed_is_the_same_as_from_the_command_line(built, tmp_path):
    # Studio's Run is 'alankar run': built as fast as it can be for this computer, as 'alankar demos' builds it
    from alankar.tools import cli
    source = (ROOT / "alankar" / "tools" / "cli.py").read_text(encoding="utf-8")
    run = source[source.index("def _run("):source.index("def _bare_metal(")]
    assert "optimise=3" in run and "for_this_computer=True" in run
    assert hasattr(cli, "_run")
    studio_c = (ROOT / "studio" / "windows" / "studio.c").read_text(encoding="utf-8")
    assert "-m alankar %ls" in studio_c and "L\"run --times-file" in studio_c   # (start_alankar, given run's words)


@windows_only
def test_a_mistake_is_shown_with_its_line(built, tmp_path):
    seen = run_in_studio(built, tmp_path, "bad.alk", 'show "Hello"\nset total to 0\nshow total plus\n')
    assert "Hello" not in seen   # (the program is checked before any of it runs)
    assert "Line 3: 'show total plus'. Something is missing after 'plus'" in seen
    assert "1 mistake to fix, the first on line 3" in seen
    assert "exit=1" in seen and "error_line=3" in seen


def _windows_of(pid):
    """The classes of a process's visible top-level windows."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            found.append(name.value)
        return True

    user32.EnumWindows(each, 0)
    return found


@windows_only
def test_opened_with_no_program_it_asks_nothing_and_fits_the_screen(built):
    import ctypes
    import time
    studio_process = subprocess.Popen([str(built)], stdin=subprocess.DEVNULL)
    try:
        deadline, seen = time.monotonic() + 20, []
        while time.monotonic() < deadline and "AlankarStudio" not in seen:
            time.sleep(0.2)
            seen = _windows_of(studio_process.pid)
        time.sleep(1)
        seen = _windows_of(studio_process.pid)
        assert "AlankarStudio" in seen
        assert "#32770" not in seen   # (no message box: there is nothing to save yet)
    finally:
        studio_process.kill()
        studio_process.wait(timeout=30)


@windows_only
def test_text_beyond_english_comes_through(built, tmp_path):
    seen = run_in_studio(built, tmp_path, "namaste.alk", 'show "नमस्ते, Alankar ✓"\n')
    assert "नमस्ते, Alankar ✓" in seen

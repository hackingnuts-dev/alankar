"""Alankar Studio (alankar/tools/studio.py, studio/windows/studio.c): its words come from the language, it builds
with the Zig that comes with Alankar into a small window program, it runs a program and shows its output, and a
mistake's line in red, and the installer puts it in the Start menu and behind .alk files."""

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
    for name in ("studio.c", "ask_ai.c"):
        source = (ROOT / "studio" / "windows" / name).read_text(encoding="utf-8")
        included |= {line.split()[1].strip("<>\"") for line in source.splitlines() if line.startswith("#include")}
    assert included <= {"windows.h", "commctrl.h", "commdlg.h", "richedit.h", "richole.h", "tom.h", "shellapi.h",
                        "shlobj.h", "stdio.h", "stdlib.h", "string.h", "wchar.h", "wctype.h", "keywords.h",
                        "wincred.h", "ask_ai.c"}   # (wincred.h: Windows Credential Manager, for AI keys)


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
    assert 'I can\'t find the sound "boom.wav"' in seen   # (the checker's warning, and the game's own, once)
    assert "carries on without it" in seen
    assert "exit=0" in seen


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

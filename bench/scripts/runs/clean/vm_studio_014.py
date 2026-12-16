"""The clean-VM pass of Alankar 0.1.4, run INSIDE the clean VM by the installed Alankar's own Python, in the
signed-in person's session (started from the Run box), so every window is on the real screen.

Part 'main' (the VM with 3D acceleration on):
1. 'alankar install games', and a small game built and run hidden (the VM has OpenGL 3.3 here): no warning lines.
2. A game whose pictures and a sound are missing (player.png, coin.png, jump.wav), through Studio's --test-script:
   Run; the Output's plain words and the "Create the missing pictures and sounds" button (a screenshot); the button
   pressed: the three made; Run again: no warning and no button.
3. The same game, its files deleted again, in Studio as a person uses it (no test script): Run, then AI > Fix this
   program with AI, with Ask AI off: Studio's own question box ("Your game's folder doesn't have these yet ...",
   a screenshot), Yes: the three made, with no AI asked (Ask AI is off, and no AI is set up in the VM).
Part 'nogl' (the same VM started again with 3D acceleration off, so Windows' basic display driver gives OpenGL 1.1):
4. The game from step 1 from the command line: the friendly message first, and raylib's two technical lines
   ("GLFW: Failed to initialize Window", "SYSTEM: Failed to initialize platform") not shown; with ALANKAR_GAME_LOG=1
   they are. Then the game in Studio: its message, on the screen.

At the moments worth a picture of the whole screen, it writes WORK/shoot-NAME and waits, so the host takes a
VirtualBox screenshot. Everything it sees goes to WORK/driver-report-PART.txt. Usage: python vm_studio_014.py WORK PART
"""
import ctypes
import os
import struct
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from pathlib import Path

work = Path(sys.argv[1])
part = sys.argv[2]
shots = work / "shots"
shots.mkdir(parents=True, exist_ok=True)
app = Path(os.environ.get("ALANKAR_VM_APP") or Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Alankar")
SETTINGS = os.environ.get("ALANKAR_STUDIO_SETTINGS_KEY", r"Software\Alankar\Studio")
os.environ["ALANKAR_STUDIO_SETTINGS_KEY"] = SETTINGS
version = (app / "current").read_text().strip()
studio_exe = next((app / "versions" / version).rglob("alankar-studio.exe"))
alankar_cmd = app / "alankar.cmd"
report = open(work / f"driver-report-{part}.txt", "w", encoding="utf-8", buffering=1)
user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
# (pointers as LPARAM: without these, ctypes passes a 64-bit address as a C int, and it overflows)
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = wintypes.LPARAM
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetDlgItem.restype = wintypes.HWND
WM_COMMAND, WM_GETTEXT, WM_GETTEXTLENGTH, BM_CLICK = 0x0111, 0x000D, 0x000E, 0x00F5
IDM_RUN, IDM_FIX_AI, IDYES = 1101, 1303, 6
QUESTION = "Fix with AI: missing pictures and sounds"
TECHNICAL = ("GLFW: Failed to initialize Window", "SYSTEM: Failed to initialize platform")
MADE = ("player.png", "coin.png", "jump.wav")


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, file=report)


class STICKYKEYS(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD)]


def sticky_keys_shortcut_off():
    """In the VM only: Windows' Sticky Keys shortcut off, so its question never covers a window."""
    SPI_GETSTICKYKEYS, SPI_SETSTICKYKEYS, SKF_HOTKEYACTIVE, SKF_CONFIRMHOTKEY = 0x003A, 0x003B, 0x4, 0x8
    keys = STICKYKEYS(ctypes.sizeof(STICKYKEYS), 0)
    user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 0)
    before = keys.dwFlags
    keys.dwFlags &= ~(SKF_HOTKEYACTIVE | SKF_CONFIRMHOTKEY)
    done = user32.SystemParametersInfoW(SPI_SETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 3)
    say(f"Sticky Keys shortcut off: {bool(done)} (flags {before:#x} -> {keys.dwFlags:#x})")


if os.environ.get("ALANKAR_VM_APP"):
    say("a dry run on the build computer: its Sticky Keys setting is left as it is")
else:
    sticky_keys_shortcut_off()


def shoot(name, seconds=8):
    """Ask the host for a picture of the whole screen, and wait while it takes it."""
    (work / f"shoot-{name}").write_text("x")
    time.sleep(seconds)


def windows_of(pid):
    found = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            found.append((hwnd, title.value))
        return True
    user32.EnumWindows(PROC(each), 0)
    return found


def wait_for(pid, starts, seconds=120):
    ends = time.time() + seconds
    while time.time() < ends:
        for hwnd, title in windows_of(pid):
            if title.startswith(starts) or starts in title:
                return hwnd
        time.sleep(0.3)
    raise TimeoutError(f"no window '{starts}' within {seconds} s")


def text_of(hwnd):
    n = user32.SendMessageW(hwnd, WM_GETTEXTLENGTH, 0, 0)
    buffer = ctypes.create_unicode_buffer(n + 1)
    user32.SendMessageW(hwnd, WM_GETTEXT, n + 1, ctypes.addressof(buffer))
    return buffer.value


def children(hwnd, kinds):
    """The text of each child window of these classes (rich-edit boxes: the editor and the output; STATIC: a
    message box's words)."""
    found = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(child, _):
        kind = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(child, kind, 64)
        if kind.value.upper().startswith(kinds):
            found.append(text_of(child))
        return True
    user32.EnumChildWindows(hwnd, PROC(each), 0)
    return found


def output_of(main):
    """Studio's Output: of its rich-edit boxes, the one that isn't the program."""
    boxes = children(main, ("RICHEDIT",))
    return next((t for t in boxes if "Built in" in t or "Making placeholders" in t or "isn't in" in t),
                boxes[-1] if boxes else "")


def capture(hwnd, path):
    """A picture of one window (PrintWindow), as a BMP file."""
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
    gdi32.SelectObject(dc, bitmap)
    user32.PrintWindow(hwnd, dc, 2)
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(dc, bitmap, 0, h, pixels, ctypes.create_string_buffer(info + b"\0" * 16), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    head = struct.pack("<2sIHHI", b"BM", 14 + 40 + w * h * 4, 0, 0, 54)
    Path(path).write_bytes(head + info + pixels.raw)
    say("captured", Path(path).name)


def alankar(*words, seconds=900, cwd=None):
    ran = subprocess.run(["cmd", "/c", str(alankar_cmd), *words], capture_output=True, text=True, timeout=seconds,
                         cwd=cwd or work, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    say(f"alankar {' '.join(words)}: exit {ran.returncode}\n{(ran.stdout + ran.stderr).strip()[-3000:]}")
    return ran


def studio_script(name, lines, screen_shots=(), env=None):
    """Studio with a --test-script; when it has saved one of screen_shots' own pictures, the host takes one of the
    whole screen (the script waits for it with a wait-ms after the screenshot line)."""
    script, out = work / f"{name}-script.txt", work / f"{name}-report.txt"
    script.write_text("\n".join(lines + ["quit", ""]), encoding="utf-8")
    # (without ALANKAR_STUDIO_SETTINGS_KEY a script's Studio neither opens nor keeps remembered tabs: its game is
    # tab 1, whatever ran before)
    clean = {k: v for k, v in os.environ.items() if k != "ALANKAR_STUDIO_SETTINGS_KEY"}
    studio = subprocess.Popen([str(studio_exe), "--test-script", str(script), str(out)], stdin=subprocess.DEVNULL,
                              env={**clean, **(env or {})})
    for own, screen in screen_shots:
        ends = time.time() + 300
        while time.time() < ends and not (shots / own).exists() and studio.poll() is None:
            time.sleep(0.3)
        time.sleep(1)
        (work / f"shoot-{screen}").write_text("x")
    try:
        studio.wait(timeout=400)
    except subprocess.TimeoutExpired:
        studio.kill()
        say(f"{name}: Studio still running after 400 s, stopped")
    say(f"{name} script: Studio exit", studio.returncode)
    text = out.read_text(encoding="utf-8") if out.exists() else "(none)"
    say(f"{name} report:\n" + text)
    return text


def made_files(folder):
    return {name: (folder / name).stat().st_size if (folder / name).exists() else None for name in MADE}


# --- the programs (original ones) ------------------------------------------------------------------------------
game_dir = work / "game"
game_dir.mkdir(exist_ok=True)
game = game_dir / "falling_box.alk"
game.write_text('create a game window showing "Falling box", 480 by 320\nset y to 20\nevery frame:\n'
                '    fill the screen with black\n    draw a rectangle 40 by 40 in orange at 220, y\n'
                '    set y to y plus 2\n    if y is more than 280:\n        set y to 20\n', encoding="utf-8")
runner_dir = work / "runner"
runner_dir.mkdir(exist_ok=True)
runner = runner_dir / "coin_runner.alk"
runner.write_text('create a game window showing "Coin runner", 480 by 320\nhero is a sprite from "player.png" at '
                  '40, 200\nevery frame:\n    fill the screen with black\n    draw hero\n'
                  '    draw the picture "coin.png" at 300, 200\n'
                  '    if the time since the game started is more than 0.5:\n        play the sound "jump.wav"\n',
                  encoding="utf-8")
HIDDEN = {"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": "60", "ALANKAR_GAME_STEP": "0.0166667"}
s = str(shots)
say(f"Alankar {version}; Studio {studio_exe}; part {part}")

if part == "main":
    # --- 1. games, with OpenGL 3.3 -------------------------------------------------------------------------------
    alankar("install", "games", "--yes", seconds=1800)
    built = alankar("build", "falling_box.alk", "-o", "falling_box.exe", cwd=game_dir)
    if built.returncode == 0:
        ran = subprocess.run([str(game_dir / "falling_box.exe")], capture_output=True, text=True, timeout=180,
                             cwd=game_dir, stdin=subprocess.DEVNULL, env={**os.environ, **HIDDEN})
        said = ran.stdout + ran.stderr
        say(f"the game, hidden, 60 frames, with 3D on: exit {ran.returncode}; technical lines shown: "
            f"{[t for t in TECHNICAL if t in said]}\n{said[-400:]}")

    # --- 2. the missing pictures and sounds: the Output's words and its button -------------------------------------
    for name in MADE:
        (runner_dir / name).unlink(missing_ok=True)
    seen = studio_script("button", [
        f"open {runner}", "wait-ms 2500", "key f5", "wait-done 1", "wait-ms 1500", "report the first run",
        f"screenshot {s}\\01-missing-button.bmp", "wait-ms 9000",
        "missing-button", "wait-done 1", "wait-ms 1000", "report made",
        f"screenshot {s}\\02-made.bmp", "wait-ms 9000",
        "key f5", "wait-done 1", "wait-ms 1000", "report the second run"],
        [("01-missing-button.bmp", "03-screen-missing-button"), ("02-made.bmp", "04-screen-made")], env=HIDDEN)
    say("the files after the button:", made_files(runner_dir))
    for heading in ("the first run", "made", "the second run"):
        part_of = seen.split(f"=== {heading}\n", 1)[-1]
        say(f"{heading}: missing_button=" + (part_of.split("missing_button=", 1)[-1][:1] if "missing_button=" in
                                                part_of else "?"))

    # --- 3. Fix with AI, as a person uses it: the question box, then Yes ------------------------------------------
    for name in MADE:
        (runner_dir / name).unlink(missing_ok=True)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SETTINGS) as k:   # (Ask AI off, as on a fresh install)
        winreg.SetValueEx(k, "AskAI", 0, winreg.REG_DWORD, 0)
    studio = subprocess.Popen([str(studio_exe), str(runner)], env={**os.environ, **HIDDEN},
                              stdin=subprocess.DEVNULL)
    try:
        main = wait_for(studio.pid, "coin_runner.alk", 60)
        time.sleep(3)
        user32.PostMessageW(main, WM_COMMAND, IDM_RUN, 0)
        ends = time.time() + 300
        while time.time() < ends and "Ran in" not in output_of(main):
            time.sleep(0.5)
        time.sleep(1.5)
        say("the Output after Run:\n" + output_of(main).strip()[-1500:])
        user32.PostMessageW(main, WM_COMMAND, IDM_FIX_AI, 0)
        box = wait_for(studio.pid, QUESTION, 60)
        time.sleep(1.5)
        say("the question box says:\n" + "\n".join(children(box, ("STATIC",))))
        capture(box, shots / "05-fix-with-ai-question.bmp")
        shoot("06-screen-fix-with-ai-question")
        user32.SendMessageW(user32.GetDlgItem(box, IDYES), BM_CLICK, 0, 0)
        ends = time.time() + 300
        while time.time() < ends and "Done. Press Run" not in output_of(main):
            time.sleep(0.5)
        time.sleep(1.5)
        capture(main, shots / "07-made-from-fix-with-ai.bmp")
        say("the Output after Yes:\n" + output_of(main).strip()[-1500:])
        say("the files after Yes:", made_files(runner_dir))
        say("any other window of Studio's (an AI dialog would be one):", [t for _, t in windows_of(studio.pid)])
    except Exception as problem:   # noqa: BLE001
        say("FIX WITH AI PROBLEM:", repr(problem))
        shoot("fix-problem")
    finally:
        studio.kill()

if part == "nogl":
    # --- 4. no OpenGL 3.3: the message first, raylib's two lines held back -----------------------------------------
    alankar("doctor", seconds=600)
    for log in ("", "1"):
        env = {**os.environ}
        env.pop("ALANKAR_GAME_LOG", None)
        if log:
            env["ALANKAR_GAME_LOG"] = log
        ran = subprocess.run([str(game_dir / "falling_box.exe")], capture_output=True, text=True, timeout=180,
                             cwd=game_dir, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", env=env)
        said = (ran.stdout + ran.stderr).strip()
        say(f"the game from the command line, 3D off, ALANKAR_GAME_LOG={log or '(not set)'}: exit {ran.returncode}; "
            f"starts with the message: {said.startswith('The game window couldn')}; technical lines shown: "
            f"{[t for t in TECHNICAL if t in said]}\n{said[-1500:]}")
    studio_script("nogl", [
        f"open {game}", "wait-ms 2500", "key f5", "wait-done 1", "wait-ms 1500", "report the game's message",
        f"screenshot {s}\\08-no-opengl-message.bmp", "wait-ms 9000"],
        [("08-no-opengl-message.bmp", "09-screen-no-opengl-message")])

say("done")
(work / f"driver-done-{part}").write_text("x")

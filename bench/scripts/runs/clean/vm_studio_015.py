"""The clean-VM pass of Alankar 0.1.5, run INSIDE the clean VM by the installed Alankar's own Python, in the
signed-in person's session (started from the Run box, by vm_pass.sh), so every window is on the real screen and
gets real mouse clicks and key presses.

1. 'alankar install games'; an old-style game (a window that isn't resizable) built and run hidden: exit 0.
2. A resizable game, built and run shown, its output kept. Each step checks the window, the clicks the game says it
   got (in its own pixels), and asks the host for a picture of the whole screen:
   a. at its own size: a click in the middle;
   b. resized wider than the game (bars at the sides): clicks near two corners, and a click on a bar (not a click);
   c. maximized; a click in the middle;
   d. F11: the window covers the whole screen without its edges; a click, and a click on a bar; F11 again: back;
   e. the program's own 'switch to full screen' (the F key) and 'leave full screen' (the G key);
   f. Escape closes it: exit 0.
3. The game in Studio: the new sentences coloured (a picture).

At the moments worth a picture of the whole screen, it writes WORK/shoot-NAME and waits, so the host takes a
VirtualBox screenshot. Everything it sees goes to WORK/driver-report-main.txt. Usage: python vm_studio_015.py WORK
"""
import ctypes
import math
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

work = Path(sys.argv[1])
shots = work / "shots"
shots.mkdir(parents=True, exist_ok=True)
app = Path(os.environ.get("ALANKAR_VM_APP") or Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Alankar")
version = (app / "current").read_text().strip()
studio_exe = next((app / "versions" / version).rglob("alankar-studio.exe"))
alankar_cmd = app / "alankar.cmd"
report = open(work / "driver-report-main.txt", "w", encoding="utf-8", buffering=1)
ctypes.windll.user32.SetProcessDPIAware()   # (window and screen sizes in real pixels)
user32 = ctypes.windll.user32
VK_F11, VK_ESCAPE, VK_F, VK_G = 0x7A, 0x1B, 0x46, 0x47
SW_MAXIMIZE, SW_RESTORE = 3, 9
problems = []


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, file=report)


def check(ok, what):
    say(("OK: " if ok else "PROBLEM: ") + what)
    if not ok:
        problems.append(what)


class STICKYKEYS(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD)]


def sticky_keys_shortcut_off():
    """In the VM only: Windows' Sticky Keys shortcut off, so its question never covers a window."""
    SPI_GETSTICKYKEYS, SPI_SETSTICKYKEYS, SKF_HOTKEYACTIVE, SKF_CONFIRMHOTKEY = 0x003A, 0x003B, 0x4, 0x8
    keys = STICKYKEYS(ctypes.sizeof(STICKYKEYS), 0)
    user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 0)
    keys.dwFlags &= ~(SKF_HOTKEYACTIVE | SKF_CONFIRMHOTKEY)
    say(f"Sticky Keys shortcut off: {bool(user32.SystemParametersInfoW(SPI_SETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 3))}")


if not os.environ.get("ALANKAR_VM_APP"):
    sticky_keys_shortcut_off()


def shoot(name, seconds=60):
    """Ask the host for a picture of the whole screen, and wait until it has taken it: vm_pass.sh deletes the request
    after the picture (a fixed wait was too short once, and two pictures showed the same moment)."""
    request = work / f"shoot-{name}"
    request.write_text("x")
    ends = time.time() + seconds
    while request.exists() and time.time() < ends:
        time.sleep(0.2)
    say(f"picture {name}: " + ("taken" if not request.exists() else f"NOT TAKEN within {seconds} s"))
    time.sleep(0.5)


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
            if title.startswith(starts):
                return hwnd
        time.sleep(0.3)
    raise TimeoutError(f"no window '{starts}' within {seconds} s")


def window_rect(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def client_box(hwnd):
    """The inside of the window, on the screen: left, top, width, height."""
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    corner = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(corner))
    return corner.x, corner.y, r.right, r.bottom


GAME_W, GAME_H = 480, 320


def picture_of(hwnd):
    """Where the game's picture is inside the window: as big as fits, in the middle (the bars around it), starting
    at a whole pixel, as games_bridge.c's place_game puts it (floorf)."""
    x, y, w, h = client_box(hwnd)
    scale = min(w / GAME_W, h / GAME_H)
    return x + math.floor((w - GAME_W * scale) / 2), y + math.floor((h - GAME_H * scale) / 2), scale, (x, y, w, h)


def click_at(sx, sy):
    user32.SetCursorPos(int(round(sx)), int(round(sy)))
    time.sleep(0.15)
    user32.mouse_event(0x0002, 0, 0, 0, 0)   # left down
    time.sleep(0.12)
    user32.mouse_event(0x0004, 0, 0, 0, 0)   # left up
    time.sleep(0.35)


def press(vk):
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.08)
    user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.3)


expected = []   # the lines the game should have shown, in order


def click_game(hwnd, gx, gy):
    left, top, scale, box = picture_of(hwnd)
    sx, sy = left + (gx + 0.5) * scale, top + (gy + 0.5) * scale
    click_at(sx, sy)
    expected.append(f"click {gx} {gy}")
    say(f"clicked game pixel {gx},{gy} at screen {sx:.0f},{sy:.0f} (inside {box}, scale {scale:.3f})")


def click_bar(hwnd):
    """A click on a black bar (whichever side has one); the game must not count it."""
    left, top, scale, (x, y, w, h) = picture_of(hwnd)
    if left - x > 8:
        sx, sy, side = x + (left - x) / 2, y + h / 2, "left"
    elif top - y > 8:
        sx, sy, side = x + w / 2, y + (top - y) / 2, "top"
    else:
        say("no bar at this size")
        return
    click_at(sx, sy)
    say(f"clicked the {side} bar at screen {sx:.0f},{sy:.0f} (expected: not a click)")


def alankar(*words, seconds=900, cwd=None):
    ran = subprocess.run(["cmd", "/c", str(alankar_cmd), *words], capture_output=True, text=True, timeout=seconds,
                         cwd=cwd or work, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    say(f"alankar {' '.join(words)}: exit {ran.returncode}\n{(ran.stdout + ran.stderr).strip()[-3000:]}")
    return ran


# --- the programs (original ones) ------------------------------------------------------------------------------
game_dir = work / "game"
game_dir.mkdir(exist_ok=True)
old = game_dir / "falling_box.alk"
old.write_text('create a game window showing "Falling box", 480 by 320\nset y to 20\nevery frame:\n'
               '    fill the screen with black\n    draw a rectangle 40 by 40 in orange at 220, y\n'
               '    set y to y plus 2\n    if y is more than 280:\n        set y to 20\n', encoding="utf-8")
game = game_dir / "window_check.alk"
game.write_text(
    'note: Window check: a resizable game; each click shows where it landed, in the game\'s own pixels.\n'
    f'create a resizable game window showing "Window check", {GAME_W} by {GAME_H}\n\n'
    'when the mouse is clicked:\n'
    '    show "click " joined with the mouse x joined with " " joined with the mouse y\n'
    'when the f key is pressed:\n    switch to full screen\n'
    'when the g key is pressed:\n    leave full screen\n\n'
    'every frame:\n'
    '    fill the screen with dark blue\n'
    f'    draw a rectangle {GAME_W} by 6 in red at 0, 0\n'
    f'    draw a rectangle {GAME_W} by 6 in red at 0, {GAME_H - 6}\n'
    f'    draw a rectangle 6 by {GAME_H} in red at 0, 0\n'
    f'    draw a rectangle 6 by {GAME_H} in red at {GAME_W - 6}, 0\n'
    '    mx is the mouse x\n    my is the mouse y\n'
    '    draw a circle of radius 8 in gold at mx, my\n'
    '    draw text "Resize me, press F11, click" in white at 20, 20, size 24\n', encoding="utf-8")
HIDDEN = {"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": "60", "ALANKAR_GAME_STEP": "0.0166667"}
screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
say(f"Alankar {version}; Studio {studio_exe}; the screen is {screen_w} by {screen_h}")

# --- 1. games, and an old-style window, hidden ------------------------------------------------------------------
alankar("install", "games", "--yes", seconds=1800)
if alankar("build", "falling_box.alk", "-o", "falling_box.exe", cwd=game_dir).returncode == 0:
    ran = subprocess.run([str(game_dir / "falling_box.exe")], capture_output=True, text=True, timeout=180,
                         cwd=game_dir, stdin=subprocess.DEVNULL, env={**os.environ, **HIDDEN})
    check(ran.returncode == 0, f"the old-style game, hidden, 60 frames: exit {ran.returncode}")

# --- 2. the resizable game on the screen -------------------------------------------------------------------------
built = alankar("build", "window_check.alk", "-o", "window_check.exe", cwd=game_dir)
check(built.returncode == 0, "the resizable game builds")
said_file = work / "window_check-output.txt"
if built.returncode == 0:
    with open(said_file, "w", encoding="utf-8") as said:
        play = subprocess.Popen([str(game_dir / "window_check.exe")], cwd=game_dir, stdin=subprocess.DEVNULL,
                                stdout=said, stderr=subprocess.STDOUT)
        try:
            hwnd = wait_for(play.pid, "Window check", 60)
            time.sleep(2)
            user32.SetForegroundWindow(hwnd)
            first = window_rect(hwnd)
            inside = client_box(hwnd)
            check(inside[2:] == (GAME_W, GAME_H), f"a: the inside is the game's own size: {inside[2:]}")
            click_game(hwnd, 240, 160)
            shoot("01-own-size")

            # b. wider than the game: bars at the sides
            user32.MoveWindow(hwnd, 40, 40, 1000, 420, True)
            time.sleep(1.5)
            say("b: resized to", window_rect(hwnd), "inside", client_box(hwnd))
            click_game(hwnd, 20, 20)
            click_game(hwnd, 460, 300)
            click_bar(hwnd)
            shoot("02-resized-bars")

            # c. maximized
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            time.sleep(1.5)
            say("c: maximized:", window_rect(hwnd), "inside", client_box(hwnd))
            click_game(hwnd, 240, 160)
            shoot("03-maximized")
            user32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(1.5)

            # d. F11: full screen and back
            user32.SetForegroundWindow(hwnd)
            press(VK_F11)
            time.sleep(2)
            full = window_rect(hwnd)
            check(full == (0, 0, screen_w, screen_h), f"d: F11 covers the whole screen: {full}")
            click_game(hwnd, 100, 200)
            click_bar(hwnd)
            shoot("04-full-screen-f11")
            press(VK_F11)
            time.sleep(2)
            back = window_rect(hwnd)
            check(back != (0, 0, screen_w, screen_h), f"d: F11 again: back in a window: {back}")
            shoot("05-after-f11")

            # e. the program's own full screen
            press(VK_F)
            time.sleep(2)
            full = window_rect(hwnd)
            check(full == (0, 0, screen_w, screen_h), f"e: 'switch to full screen' (F) covers the screen: {full}")
            click_game(hwnd, 400, 50)
            shoot("06-full-screen-program")
            press(VK_G)
            time.sleep(2)
            back = window_rect(hwnd)
            check(back != (0, 0, screen_w, screen_h), f"e: 'leave full screen' (G): back in a window: {back}")

            # f. Escape closes it
            press(VK_ESCAPE)
            play.wait(timeout=30)
            check(play.returncode == 0, f"f: Escape closes the game: exit {play.returncode}")
        except Exception as problem:   # noqa: BLE001
            check(False, f"the resizable game: {problem!r}")
            shoot("game-problem")
        finally:
            if play.poll() is None:
                play.kill()
    lines = [line.strip() for line in said_file.read_text(encoding="utf-8", errors="replace").splitlines()
             if line.strip()]
    say("the game showed:\n  " + "\n  ".join(lines))
    check(lines == expected, f"the clicks the game got are the ones made, in its own pixels, none from the bars "
                             f"(expected {expected})")

# --- 3. Studio colours the new sentences ---------------------------------------------------------------------------
script, out = work / "studio-script.txt", work / "studio-report.txt"
script.write_text("\n".join([f"open {game}", "wait-ms 3000", f"screenshot {shots}\\07-studio.bmp", "wait-ms 7000",
                             "quit", ""]), encoding="utf-8")
clean = {k: v for k, v in os.environ.items() if k != "ALANKAR_STUDIO_SETTINGS_KEY"}
studio = subprocess.Popen([str(studio_exe), "--test-script", str(script), str(out)], stdin=subprocess.DEVNULL,
                          env=clean)
ends = time.time() + 120
while time.time() < ends and not (shots / "07-studio.bmp").exists() and studio.poll() is None:
    time.sleep(0.3)
time.sleep(1)
shoot("08-screen-studio")
try:
    studio.wait(timeout=120)
except subprocess.TimeoutExpired:
    studio.kill()
    say("Studio still running after 120 s, stopped")
say("Studio exit", studio.returncode, "report:\n" + (out.read_text(encoding="utf-8") if out.exists() else "(none)"))

say(f"problems: {len(problems)}" + "".join(f"\n  {p}" for p in problems))
say("done")
(work / "driver-done-main").write_text("x")

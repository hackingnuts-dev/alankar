"""The clean-VM pass of Alankar Studio 0.1.2, run INSIDE the clean VM by the installed Alankar's own Python, in the
signed-in person's session (started from the Run box), so every window is on the real screen.

1. Tabs and the Answer box, through Studio's own --test-script (Studio saves its own screenshots, as .bmp):
   two programs in two tabs; the asking one run, its question waits in the Answer box; "abc" is asked again; 4
   answers it; the other tab run, each with its own output. Then Studio is closed and opened again: the tabs come
   back.
2. Fix with AI with the stand-in AI: a small HTTP server in this script answers as LM Studio would (nothing leaves
   the VM); Studio's AI settings (the VM's own) are on, with LM Studio chosen; a broken program is opened, AI > Fix
   this program with AI, a sentence typed, See the cost, Send; the fixed program goes into the editor, not saved.
3. The built-in sounds and pictures: 'alankar assets', and 'alankar assets missing' for a copy of the owner's
   run-and-gun game (the copy has no sounds or pictures with it); then the game built and played hidden with keys,
   with the drawing check, its frames saved, and 'alankar probe' (Fix with AI's test run) on it; then shown on the
   screen. (This needs the games pillar, downloaded in the VM, and OpenGL 3.3 in the VM.) Before anything, Windows'
   Sticky Keys shortcut is turned off in the VM.

At the moments worth a picture of the whole screen, it writes WORK/shoot-NAME and waits, so the host takes a
VirtualBox screenshot. Everything it sees goes to WORK/driver-report.txt. Usage: python vm_studio_012.py WORK
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

work = Path(sys.argv[1])
shots = work / "shots"
shots.mkdir(parents=True, exist_ok=True)
# (ALANKAR_VM_APP and ALANKAR_STUDIO_SETTINGS_KEY: for a dry run on the build computer, with another Alankar and
# Studio settings of its own, so the person's own install and settings are never touched)
app = Path(os.environ.get("ALANKAR_VM_APP") or Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Alankar")
SETTINGS = os.environ.get("ALANKAR_STUDIO_SETTINGS_KEY", r"Software\Alankar\Studio")
# (a --test-script Studio remembers its tabs only with settings named for it, so it never touches a person's; in
# the VM these are the VM's own)
os.environ["ALANKAR_STUDIO_SETTINGS_KEY"] = SETTINGS
version = (app / "current").read_text().strip()
studio_exe = next((app / "versions" / version).rglob("alankar-studio.exe"))
alankar_cmd = app / "alankar.cmd"
report = open(work / "driver-report.txt", "w", encoding="utf-8", buffering=1)
user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
WM_COMMAND, WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH, WM_CLOSE, BM_CLICK = 0x0111, 0x000C, 0x000D, 0x000E, 0x0010, 0x00F5
IDM_FIX_AI, ID_ASK_TEXT, ID_ASK_SEND = 1303, 4101, 4103


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, file=report)


class STICKYKEYS(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD)]


def sticky_keys_shortcut_off():
    """In the VM only: Windows' Sticky Keys shortcut (Shift five times) off, so its question never covers a window
    (it did cover the game, in a pass with no Shift pressed by anything here). Never on the build computer."""
    SPI_GETSTICKYKEYS, SPI_SETSTICKYKEYS, SKF_HOTKEYACTIVE, SKF_CONFIRMHOTKEY = 0x003A, 0x003B, 0x4, 0x8
    keys = STICKYKEYS(ctypes.sizeof(STICKYKEYS), 0)
    user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 0)
    before = keys.dwFlags
    keys.dwFlags &= ~(SKF_HOTKEYACTIVE | SKF_CONFIRMHOTKEY)
    done = user32.SystemParametersInfoW(SPI_SETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 3)  # (saved, and said)
    user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, keys.cbSize, ctypes.byref(keys), 0)
    say(f"Sticky Keys shortcut off: {bool(done)} (flags {before:#x} -> {keys.dwFlags:#x}; "
        f"shortcut active now: {bool(keys.dwFlags & SKF_HOTKEYACTIVE)})")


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


def texts_in(hwnd):
    """The text of each rich-edit box in a window (the editor and the output)."""
    found = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(child, _):
        kind = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(child, kind, 64)
        if kind.value.upper().startswith("RICHEDIT"):
            n = user32.SendMessageW(child, WM_GETTEXTLENGTH, 0, 0)
            buffer = ctypes.create_unicode_buffer(n + 1)
            user32.SendMessageW(child, WM_GETTEXT, n + 1, buffer)
            found.append(buffer.value)
        return True
    user32.EnumChildWindows(hwnd, PROC(each), 0)
    return found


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
    import struct
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(dc, bitmap, 0, h, pixels, ctypes.create_string_buffer(info + b"\0" * 16), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    head = struct.pack("<2sIHHI", b"BM", 14 + 40 + w * h * 4, 0, 0, 54)
    Path(path).write_bytes(head + info + pixels.raw)
    say("captured", Path(path).name)


# --- the programs (original ones) ------------------------------------------------------------------------------
add = work / "add_up.alk"
add.write_text('set total to 0\nfor each number from 1 to 100:\n    set total to total plus number\n'
               'show "Total: " joined with total\n', encoding="utf-8")
boats = work / "river_boats.alk"
boats.write_text('ask "How many boats are on the river?" and call it boats as a whole number\n'
                 'make sure boats is more than 0\nshow "There are " joined with boats joined with " boats."\n',
                 encoding="utf-8")
broken = work / "greeting.alk"
broken.write_text('shwo "Hello from the clean VM"\n', encoding="utf-8")
FIXED = 'show "Hello from the clean VM"\n'

# --- 1. tabs and the Answer box ----------------------------------------------------------------------------------
say(f"Alankar {version}; Studio {studio_exe}")
script, script_out = work / "tabs-script.txt", work / "tabs-report.txt"
s = str(shots)
script.write_text("\n".join([
    f"open {add}", f"open {boats}", "wait-ms 2500", f"screenshot {s}\\01-two-tabs.bmp",
    "key f5", "wait-asked 2", "wait-ms 1500", "report the question waits", f"screenshot {s}\\02-question-waits.bmp",
    "wait-ms 9000",                                     # (the host's picture of the whole screen: see below)
    "answer abc", "wait-ms 2500", "report abc", f"screenshot {s}\\03-abc-is-asked-again.bmp",
    "answer 4", "wait-done 2", "wait-ms 1500", "report answered", f"screenshot {s}\\04-answered.bmp",
    "click 1", "key f5", "wait-done 1", "wait-ms 1500", "report the other tab ran",
    f"screenshot {s}\\05-first-tab-its-own-output.bmp",
    "click 2", "wait-ms 1500", f"screenshot {s}\\06-second-tab-its-own-output.bmp", "report tabs", "quit", ""]),
    encoding="utf-8")
studio = subprocess.Popen([str(studio_exe), "--test-script", str(script), str(script_out)], stdin=subprocess.DEVNULL)
# (the question's whole-screen picture: when Studio has saved 02, it waits 9 s for the host)
ends = time.time() + 300
while time.time() < ends and not (shots / "02-question-waits.bmp").exists() and studio.poll() is None:
    time.sleep(0.3)
time.sleep(1)
(work / "shoot-07-screen-question-waits").write_text("x")
studio.wait(timeout=400)
say("tabs script: Studio exit", studio.returncode)
say("tabs report:\n" + (script_out.read_text(encoding="utf-8") if script_out.exists() else "(none)"))

studio = subprocess.Popen([str(studio_exe)], stdin=subprocess.DEVNULL)   # (opened again, with no file)
try:
    main = wait_for(studio.pid, "Alankar Studio", 60)
    time.sleep(4)
    capture(main, shots / "08-opened-again-the-tabs-are-back.bmp")
    shoot("09-screen-tabs-are-back")
    user32.PostMessageW(main, WM_CLOSE, 0, 0)
    studio.wait(timeout=30)
    say("reopened Studio closed, exit", studio.returncode)
except Exception as problem:   # noqa: BLE001
    say("REOPEN PROBLEM:", repr(problem))
    studio.kill()

# --- 2. Fix with AI, with the stand-in AI -------------------------------------------------------------------------
seen = []


class Handler(BaseHTTPRequestHandler):
    def _reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        seen.append(("GET", self.path))
        self._reply({"data": [{"id": "deepseek-r1-0528-qwen3-8b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(("POST", self.path, body))
        self._reply({"choices": [{"message": {"role": "assistant", "content": f"Fixed:\n```alankar\n{FIXED}```"}}]})

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SETTINGS) as k:   # (the VM's own settings)
    winreg.SetValueEx(k, "AskAI", 0, winreg.REG_DWORD, 1)
    winreg.SetValueEx(k, "AIProvider", 0, winreg.REG_SZ, "lmstudio")
    winreg.SetValueEx(k, "AIModel", 0, winreg.REG_SZ, "deepseek-r1-0528-qwen3-8b")
env = {**os.environ, "ALANKAR_AI_TEST_URL": f"http://127.0.0.1:{server.server_address[1]}"}
studio = subprocess.Popen([str(studio_exe), str(broken)], env=env, stdin=subprocess.DEVNULL)
try:
    main = wait_for(studio.pid, "greeting.alk", 60)
    time.sleep(3)
    user32.PostMessageW(main, WM_COMMAND, IDM_FIX_AI, 0)
    popup = wait_for(studio.pid, "Fix with AI", 60)
    time.sleep(1)
    user32.SendMessageW(user32.GetDlgItem(popup, ID_ASK_TEXT), WM_SETTEXT, 0,
                        ctypes.c_wchar_p("It should greet the clean VM."))
    user32.SendMessageW(user32.GetDlgItem(popup, ID_ASK_SEND), BM_CLICK, 0, 0)   # (See the cost)
    time.sleep(3)
    capture(popup, shots / "10-fix-dialog-the-cost-and-the-test-run-said.bmp")
    shoot("11-screen-fix-dialog")
    say("stand-in AI asked before Send:", len([x for x in seen if x[0] == "POST"]), "times")
    user32.SendMessageW(user32.GetDlgItem(popup, ID_ASK_SEND), BM_CLICK, 0, 0)   # (Send)
    ends, texts = time.time() + 400, []
    while time.time() < ends:
        texts = texts_in(main)
        if any("The fixed program is in the editor" in t or "still wrong" in t or "is as it was" in t for t in texts):
            break
        time.sleep(1)
    time.sleep(2)
    capture(main, shots / "12-fixed-in-the-editor-not-saved.bmp")
    shoot("13-screen-fixed")
    say("stand-in AI asked:", len([x for x in seen if x[0] == "POST"]), "times")
    for t in texts_in(main):
        say("--- a box in Studio:\n" + t.strip()[-1500:])
    say("the file on disk, still as it was:", repr(broken.read_text(encoding="utf-8")))
finally:
    studio.kill()
    server.shutdown()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SETTINGS) as k:
        winreg.SetValueEx(k, "AskAI", 0, winreg.REG_DWORD, 0)

# --- 3. the built-in sounds and pictures, and the owner's game (a copy) -----------------------------------------------


def alankar(*words, seconds=900, extra=None):
    ran = subprocess.run(["cmd", "/c", str(alankar_cmd), *words], capture_output=True, text=True, timeout=seconds,
                         cwd=work / "game", stdin=subprocess.DEVNULL, env={**os.environ, **(extra or {})})
    say(f"alankar {' '.join(words)}: exit {ran.returncode}\n{(ran.stdout + ran.stderr).strip()[-2500:]}")
    return ran


(work / "game").mkdir(exist_ok=True)
shutil.copy(work / "contra-art.alk", work / "game" / "contra-art.alk")
alankar("assets")
alankar("assets", "missing", "contra-art.alk")
say("made:", sorted(p.name for p in (work / "game").iterdir()))
alankar("install", "games", "--yes")
built = alankar("build", "contra-art.alk", "-o", "contra-art.exe")
if built.returncode == 0:
    RIGHT, SPACE, X = 262, 32, 88
    keys = [f"5:key {RIGHT} down", f"50:key {RIGHT} up"] + [f"{f}:key {SPACE} down; {f + 2}:key {SPACE} up"
                                                           for f in (120, 330)]
    keys += [f"{f}:key {X} down; {f + 2}:key {X} up" for f in range(60, 600, 12)]
    for frames in (150, 300, 480):   # (hidden, as Fix with AI's test run is; with the drawing check)
        ran = subprocess.run([str(work / "game" / "contra-art.exe")], capture_output=True, text=True, timeout=180,
                             cwd=work / "game", stdin=subprocess.DEVNULL,
                             env={**os.environ, "ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": str(frames),
                                  "ALANKAR_GAME_STEP": str(1 / 60), "ALANKAR_GAME_INPUT": "; ".join(keys),
                                  "ALANKAR_GAME_STATS": "1", "ALANKAR_GAME_CHECK_DRAWN": "1",
                                  "ALANKAR_GAME_SCREENSHOT": str(shots / f"14-game-frame-{frames}.png")})
        said = (ran.stdout + ran.stderr).strip()
        checked = next((line for line in said.splitlines() if line.startswith("ALANKAR_GAME_STATS ")), "")
        drawing = {k: v for k, v in json.loads(checked.removeprefix("ALANKAR_GAME_STATS ")).items()
                   if k in ("frames", "looked_at", "drawn")} if checked else "no stats"
        others = [line for line in said.splitlines() if not line.startswith("ALANKAR_GAME_STATS ")]
        say(f"game, {frames} frames, hidden: exit {ran.returncode}; drawing check {drawing}; {' '.join(others)[-300:]}")
    alankar("probe", "contra-art.alk")   # (Fix with AI's own test run: 10 s hidden, the drawing check included)
    # (and once on the screen, for the host's picture: 6 seconds, the same keys)
    game = subprocess.Popen([str(work / "game" / "contra-art.exe")], cwd=work / "game", stdin=subprocess.DEVNULL,
                            env={**os.environ, "ALANKAR_GAME_FRAMES": "600", "ALANKAR_GAME_INPUT": "; ".join(keys)})
    time.sleep(5)
    shoot("15-screen-game-running", 4)
    try:
        game.wait(timeout=60)
        say("game on the screen: exit", game.returncode)
    except subprocess.TimeoutExpired:
        game.kill()
        say("game on the screen: still running after 60 s, stopped")
say("done")
(work / "driver-done").write_text("x")

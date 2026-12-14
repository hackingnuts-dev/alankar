"""The clean-VM pass of Alankar 0.1.3, run INSIDE the clean VM by the installed Alankar's own Python, in the
signed-in person's session (started from the Run box), so every window is on the real screen.

Part 'main' (the VM with 3D acceleration on):
1. The tab ✕ and the debugger, through Studio's own --test-script: two programs in two tabs, the mouse over the
   first tab's ✕ (highlighted); then a breakpoint on line 3 by a click on its number, Debug (Ctrl+F5), paused there,
   Step (F10) to line 4, the Debug panel explaining the line and listing the names; then Stop.
2. Pictures in Fix with AI, and the review of the AI's changes, with the stand-in AI: a small HTTP server in this
   script answers as LM Studio would with a model that can see (nothing leaves the VM). A broken program is opened,
   AI > Fix this program with AI, a picture is added (the debugger's screenshot from step 1, as if pasted), a
   sentence typed, See the cost, Send; the AI's answer opens in "Review the AI's changes"; Apply all.
3. 'alankar install ai': the VM has no NVIDIA card, so it should choose LibTorch built for the processor; then a
   small network program built and run with it, and 'alankar doctor'.
4. 'alankar install games', and a small game built and run hidden (the VM has OpenGL 3.3 here).
Part 'nogl' (the same VM started again with 3D acceleration off, so Windows' basic display driver gives OpenGL 1.1):
5. 'alankar doctor' (its OpenGL line), and the game from step 4 run in Studio: its message, on the screen.
Part 'fix': steps 1 and 2 only (to run them again).

At the moments worth a picture of the whole screen, it writes WORK/shoot-NAME and waits, so the host takes a
VirtualBox screenshot. Everything it sees goes to WORK/driver-report-PART.txt. Usage: python vm_studio_013.py WORK PART
"""
import ctypes
import json
import os
import struct
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, HTTPServer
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
WM_COMMAND, WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH, WM_CLOSE, BM_CLICK = 0x0111, 0x000C, 0x000D, 0x000E, 0x0010, 0x00F5
WM_COPYDATA = 0x004A
IDM_FIX_AI, ID_ASK_TEXT, ID_ASK_COST, ID_ASK_SEND = 1303, 4101, 4102, 4103
ID_REVIEW_ALL = 4203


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


def texts_in(hwnd):
    """The text of each rich-edit box in a window (the editor and the output)."""
    found = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(child, _):
        kind = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(child, kind, 64)
        if kind.value.upper().startswith("RICHEDIT"):
            found.append(text_of(child))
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


def studio_script(name, lines, screen_shots=()):
    """Studio with a --test-script; when it has saved one of screen_shots' own pictures, the host takes one of the
    whole screen (the script waits for it with a wait-ms after the screenshot line)."""
    script, out = work / f"{name}-script.txt", work / f"{name}-report.txt"
    script.write_text("\n".join(lines + ["quit", ""]), encoding="utf-8")
    studio = subprocess.Popen([str(studio_exe), "--test-script", str(script), str(out)], stdin=subprocess.DEVNULL)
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
    say(f"{name} report:\n" + (out.read_text(encoding="utf-8") if out.exists() else "(none)"))


# --- the programs (original ones) ------------------------------------------------------------------------------
counting = work / "counting_stars.alk"
counting.write_text('set stars to 0\nset nights to 3\nfor each night from 1 to nights:\n'
                    '    set stars to stars plus night times 2\nshow "Stars counted: " joined with stars\n',
                    encoding="utf-8")
greeting = work / "greeting.alk"
greeting.write_text('set name to "the clean VM"\nshwo "Hello from " joined with name\nshow "Goodbye"\n',
                    encoding="utf-8")
FIXED = 'set name to "the clean VM"\nshow "Hello from " joined with name\nshow "Goodbye"\n'
game_dir = work / "game"
game_dir.mkdir(exist_ok=True)
game = game_dir / "falling_box.alk"
game.write_text('create a game window showing "Falling box", 480 by 320\nset y to 20\nevery frame:\n'
                '    fill the screen with black\n    draw a rectangle 40 by 40 in orange at 220, y\n'
                '    set y to y plus 2\n    if y is more than 280:\n        set y to 20\n', encoding="utf-8")
TINY = ("low is a list of 0, 0\nhigh is a list of 1, 1\nrows is a list of low, high\nanswers is a list of 0, 1\n"
        "tiny is a data set from rows and answers\ncreate a network called small with layers of 2, 4 and 2\n"
        "show where networks run\ntrain small on tiny 200 times\nask small about high\nshow answer\nshow small\n")
s = str(shots)
say(f"Alankar {version}; Studio {studio_exe}; part {part}")

if part in ("main", "fix"):   # ('fix': steps 1 and 2 only; step 2's picture is step 1's screenshot)
    # --- 1. the tab ✕ and the debugger -------------------------------------------------------------------------
    studio_script("debug", [
        f"open {greeting}", f"open {counting}", "wait-ms 2500", "hover 1", "wait-ms 800",
        f"screenshot {s}\\01-tab-cross-highlighted.bmp", "wait-ms 9000",
        "line-number 4", "wait-ms 500", "key ctrl+f5", "wait-paused 4", "debug-button continue", "wait-paused 4",
        "wait-ms 1200", "report paused on line 4 the second time",
        f"screenshot {s}\\02-debugger-paused.bmp", "wait-ms 9000",
        "debug-button stop", "wait-debug-done", "wait-ms 1000", "report stopped"],
        [("01-tab-cross-highlighted.bmp", "03-screen-tab-cross"), ("02-debugger-paused.bmp", "04-screen-debugger")])

    # --- 2. pictures in Fix with AI, and the review of the AI's changes ------------------------------------------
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
            # (as LM Studio's own list, /api/v0/models, says it: "vlm", a model that reads pictures)
            self._reply({"data": [{"id": "qwen3-vl-8b-instruct", "type": "vlm"}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            pictures = sum(1 for m in body.get("messages", []) if isinstance(m.get("content"), list)
                           for p in m["content"] if p.get("type") == "image_url")
            seen.append(("POST", self.path, pictures))
            self._reply({"choices": [{"message": {"role": "assistant",
                                                  "content": f"Fixed:\n```alankar\n{FIXED}```"}}]})

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SETTINGS) as k:   # (the VM's own settings)
        winreg.SetValueEx(k, "AskAI", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "AIProvider", 0, winreg.REG_SZ, "lmstudio")
        winreg.SetValueEx(k, "AIModel", 0, winreg.REG_SZ, "qwen3-vl-8b-instruct")
    env = {**os.environ, "ALANKAR_AI_TEST_URL": f"http://127.0.0.1:{server.server_address[1]}",
           "ALANKAR_STUDIO_TEST_PICTURES": "1"}
    studio = subprocess.Popen([str(studio_exe), str(greeting)], env=env, stdin=subprocess.DEVNULL)
    try:
        main = wait_for(studio.pid, "greeting.alk", 60)
        time.sleep(3)
        user32.PostMessageW(main, WM_COMMAND, IDM_FIX_AI, 0)
        popup = wait_for(studio.pid, "Fix with AI", 60)
        time.sleep(1)

        class Data(ctypes.Structure):
            _fields_ = [("kind", ctypes.c_size_t), ("size", wintypes.DWORD), ("data", ctypes.c_void_p)]
        picture = ctypes.create_unicode_buffer(str(shots / "02-debugger-paused.bmp"))   # (as if pasted: kind 2)
        data = Data(2, ctypes.sizeof(picture), ctypes.cast(picture, ctypes.c_void_p))
        say("picture added:", bool(user32.SendMessageW(popup, WM_COPYDATA, 0, ctypes.addressof(data))))
        words = ctypes.create_unicode_buffer("It should greet the clean VM, as in the picture.")
        user32.SendMessageW(user32.GetDlgItem(popup, ID_ASK_TEXT), WM_SETTEXT, 0, ctypes.addressof(words))
        user32.SendMessageW(user32.GetDlgItem(popup, ID_ASK_SEND), BM_CLICK, 0, 0)   # (See the cost)
        time.sleep(3)
        say("the cost shown:", text_of(user32.GetDlgItem(popup, ID_ASK_COST)))
        capture(popup, shots / "05-fix-with-ai-a-picture.bmp")
        shoot("06-screen-fix-with-ai-a-picture")
        say("stand-in AI asked before Send:", len([x for x in seen if x[0] == "POST"]), "times")
        user32.SendMessageW(user32.GetDlgItem(popup, ID_ASK_SEND), BM_CLICK, 0, 0)   # (Send)
        review = wait_for(studio.pid, "Review the AI's changes", 400)
        time.sleep(2)
        capture(review, shots / "07-review-the-ai-s-changes.bmp")
        shoot("08-screen-review")
        say("stand-in AI asked:", [x for x in seen if x[0] == "POST"], "(the last number: pictures sent)")
        say("the editor before Apply all:", repr(texts_in(main)[0][:200]) if texts_in(main) else "(none)")
        user32.SendMessageW(user32.GetDlgItem(review, ID_REVIEW_ALL), BM_CLICK, 0, 0)
        time.sleep(2)
        capture(main, shots / "09-applied.bmp")
        for t in texts_in(main):
            say("--- a box in Studio:\n" + t.strip()[-1200:])
        say("the file on disk, still as it was:", repr(greeting.read_text(encoding="utf-8")))
    except Exception as problem:   # noqa: BLE001
        say("FIX WITH AI PROBLEM:", repr(problem))
        shoot("fix-problem")
    finally:
        studio.kill()
        server.shutdown()
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SETTINGS) as k:
            winreg.SetValueEx(k, "AskAI", 0, winreg.REG_DWORD, 0)

if part == "main":
    # --- 3. alankar install ai: the processor's LibTorch, here with no NVIDIA card -------------------------------
    alankar("install", "ai", "--yes", seconds=1800)
    (work / "tiny.alk").write_text(TINY, encoding="utf-8")
    alankar("run", "tiny.alk", seconds=900)
    alankar("doctor", seconds=600)

    # --- 4. games, with OpenGL 3.3 -------------------------------------------------------------------------------
    alankar("install", "games", "--yes", seconds=1800)
    built = alankar("build", "falling_box.alk", "-o", "falling_box.exe", cwd=game_dir)
    if built.returncode == 0:
        ran = subprocess.run([str(game_dir / "falling_box.exe")], capture_output=True, text=True, timeout=180,
                             cwd=game_dir, stdin=subprocess.DEVNULL,
                             env={**os.environ, "ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": "120"})
        say(f"the game, hidden, 120 frames, with 3D on: exit {ran.returncode} {(ran.stdout + ran.stderr)[-400:]}")

if part == "nogl":
    # --- 5. no OpenGL 3.3: doctor, and the game in Studio ---------------------------------------------------------
    alankar("doctor", seconds=600)
    ran = subprocess.run([str(game_dir / "falling_box.exe")], capture_output=True, text=True, timeout=180,
                         cwd=game_dir, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    say(f"the game, from the command line, with 3D off: exit {ran.returncode}\n{(ran.stdout + ran.stderr)[-1500:]}")
    studio_script("nogl", [
        # (the game is tab 3: Studio opens again the two tabs step 1 left open)
        f"open {game}", "wait-ms 2500", "key f5", "wait-done 3", "wait-ms 1500", "report the game's message",
        f"screenshot {s}\\10-no-opengl-message.bmp", "wait-ms 9000"],
        [("10-no-opengl-message.bmp", "11-screen-no-opengl-message")])

say("done")
(work / f"driver-done-{part}").write_text("x")

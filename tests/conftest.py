"""Every test's files (its programs, the programs built from them, screenshots, saved shapes, ...) go in test-output/
in the project, not the system's temporary folder, so they can be looked at where the project is. The folder is
git-ignored, and pytest empties it at the start of each run (so it holds the last run's files).

Programs Alankar builds for itself while a test runs (alankar run and test, the debugger, the interactive prompt)
go in test-output/builds too, through ALANKAR_WORK_FOLDER (see alankar/workfolders.py): nothing is built in the
temporary folder."""

import functools
import os
from pathlib import Path

import pytest

OUTPUT = Path(__file__).resolve().parents[1] / "test-output"


def pytest_configure(config):
    if config.option.basetemp is None:  # (unless the run says where, with --basetemp)
        config.option.basetemp = str(OUTPUT)
    os.environ["ALANKAR_WORK_FOLDER"] = str(Path(config.option.basetemp).resolve() / "builds")
    # (no programs saved by 'alankar run' in ~/.alankar/cache/runs: each test's run is built, as it was written;
    # tests/test_saved_runs.py turns saving on, in a folder of its own)
    os.environ["ALANKAR_RUN_CACHE_MB"] = "0"


class WindowsOnlyFile(pytest.File):
    """On Linux, the test file of a pillar that is Windows only for now: not even imported (it may load Windows'
    own libraries as it starts), but one test that is skipped, saying which pillar and what Linux would use."""

    def collect(self):
        yield WindowsOnlyTests.from_parent(self, name="Windows only, for now")


class WindowsOnlyTests(pytest.Item):
    def runtest(self):
        from alankar.platforms import BY_TEST, reason
        pytest.skip(reason(BY_TEST[self.path.name]))

    def reportinfo(self):
        return self.path, 0, self.name


def pytest_pycollect_makemodule(module_path, parent):
    from alankar.platforms import BY_TEST, on_linux
    if on_linux() and module_path.name in BY_TEST:
        return WindowsOnlyFile.from_parent(parent, path=module_path)
    return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """On Linux, a test stopped by a pillar (or part of one) that is Windows only for now is skipped, saying which
    and what Linux would use: alankar/platforms.py says what is, and the build refuses it by its line, so a test
    file needs no marks of its own as a pillar comes over part by part."""
    outcome = yield
    report = outcome.get_result()
    if call.excinfo is None or not report.failed:
        return
    from alankar.platforms import WindowsOnlyForNow, on_linux, reason
    if on_linux() and call.excinfo.errisinstance(WindowsOnlyForNow):
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1] or 0, "Skipped: " + reason(call.excinfo.value.entry))
        return
    lacking = _what_this_computer_lacks(item, str(report.longrepr))
    if lacking:
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1] or 0, "Skipped: " + lacking)


# Windows computers without a graphics card that does OpenGL 3.3, or without a sound device: GitHub's runners, a
# virtual machine. A test that failed there because of it is skipped, saying so. Each is checked by asking Windows
# itself, so on a computer that has them, such a failure stays a failure.
GAME_WINDOWS = ("test_games.py", "test_healthcare.py", "test_healthcare_scans.py", "test_robotics.py",
                "test_system.py", "test_learning_docs.py", "test_ai_fixer.py", "test_ai_games.py", "test_studio.py")


def _what_this_computer_lacks(item, said: str) -> str | None:
    import sys
    if sys.platform != "win32":
        return None
    if not _has_opengl_33() and (item.path.name in GAME_WINDOWS and ("OpenGL" in said or item.path.name ==
                                                                      "test_games.py" and "_in_a_browser" not in item.name)):
        return "this computer's graphics don't do OpenGL 3.3 (a CI runner or virtual machine), so no game window opens"
    if not _has_a_sound_device() and "speaker or headphones" in said:
        return "this computer has no sound device (a CI runner or virtual machine)"
    return None


@functools.cache
def _has_a_sound_device() -> bool:
    import ctypes
    return ctypes.windll.winmm.waveOutGetNumDevs() > 0


@functools.cache
def _has_opengl_33() -> bool:
    """Whether Windows gives a program an OpenGL 3.3 (or later) context: asked in a hidden window of this
    process, through WGL, as GLFW (raylib) does."""
    import ctypes
    from ctypes import wintypes
    user32, gdi32, opengl = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.opengl32
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                       wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    opengl.wglCreateContext.restype = ctypes.c_void_p
    opengl.wglCreateContext.argtypes = [wintypes.HDC]
    opengl.wglMakeCurrent.argtypes = [wintypes.HDC, ctypes.c_void_p]
    opengl.wglDeleteContext.argtypes = [ctypes.c_void_p]
    opengl.glGetString.restype = ctypes.c_char_p
    gdi32.ChoosePixelFormat.argtypes = [wintypes.HDC, ctypes.c_void_p]
    gdi32.SetPixelFormat.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_void_p]

    class PIXELFORMATDESCRIPTOR(ctypes.Structure):
        _fields_ = [("nSize", wintypes.WORD), ("nVersion", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("iPixelType", ctypes.c_ubyte), ("cColorBits", ctypes.c_ubyte), ("rest", ctypes.c_ubyte * 16),
                    ("cDepthBits", ctypes.c_ubyte), ("more", ctypes.c_ubyte * 5), ("dwLayerMask", wintypes.DWORD),
                    ("dwVisibleMask", wintypes.DWORD), ("dwDamageMask", wintypes.DWORD)]

    window = user32.CreateWindowExW(0, "STATIC", "opengl check", 0, 0, 0, 16, 16, None, None, None, None)
    if not window:
        return False
    try:
        dc = user32.GetDC(window)
        pfd = PIXELFORMATDESCRIPTOR(nSize=ctypes.sizeof(PIXELFORMATDESCRIPTOR), nVersion=1,
                                    dwFlags=0x4 | 0x20 | 0x1, iPixelType=0, cColorBits=32, cDepthBits=24)
        format_number = gdi32.ChoosePixelFormat(dc, ctypes.byref(pfd))
        if not format_number or not gdi32.SetPixelFormat(dc, format_number, ctypes.byref(pfd)):
            return False
        context = opengl.wglCreateContext(dc)
        if not context:
            return False
        try:
            opengl.wglMakeCurrent(dc, context)
            version = (opengl.glGetString(0x1F02) or b"0.0").decode("ascii", "replace")  # (GL_VERSION)
            major, minor = (int(part) for part in version.split()[0].split(".")[:2])
            return (major, minor) >= (3, 3)
        finally:
            opengl.wglMakeCurrent(None, None)
            opengl.wglDeleteContext(context)
    except (OSError, ValueError):
        return False
    finally:
        user32.DestroyWindow(window)


def pytest_collection_modifyitems(config, items):
    """Timing tests (marked 'timing': they measure how fast something runs, so a busy computer can fail them) run
    on their own, after the rest: 'pytest -m timing'. A run that doesn't ask for them leaves them out.

    On Linux, the tests marked windows_only are skipped: windows_only("internet") names a pillar that is Windows only
    for now (alankar/platforms.py), used by a test in a file about something else; windows_only("why") is a test
    about Windows itself, such as its Recycle Bin or its programs' version details. (A whole file about such a
    pillar is skipped above.)"""
    from alankar.platforms import BY_KEY, on_linux, reason
    if on_linux():
        for item in items:
            marked = item.get_closest_marker("windows_only")
            if marked is not None:
                why = marked.args[0] if marked.args else "it is about Windows itself."
                item.add_marker(pytest.mark.skip(reason=reason(BY_KEY[why]) if why in BY_KEY else
                                                 "About Windows itself: " + why))
    if "timing" in (config.option.markexpr or ""):
        return
    timing = [item for item in items if item.get_closest_marker("timing")]
    if timing:
        config.hook.pytest_deselected(items=timing)
        items[:] = [item for item in items if not item.get_closest_marker("timing")]


@pytest.fixture(autouse=True, scope="session")
def _emptied_first(tmp_path_factory):
    """Empty the output folder before any test builds in it (pytest does, the first time it is asked for it)."""
    tmp_path_factory.getbasetemp()


# A stand-in for another program that holds a port: it listens on 127.0.0.1, says its port and its process number
# (a venv's python.exe on Windows starts the real one as a child, so a test can't know it otherwise), then waits
# until its input ends.
HOLDER = """import os, socket, sys
s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen()
print(s.getsockname()[1], os.getpid(), flush=True)
sys.stdin.read()
"""


@pytest.fixture
def another_program_holding_a_port(tmp_path):
    """(port, process number) of a stand-in program listening on that port, started and stopped by the test."""
    import subprocess
    import sys
    script = tmp_path / "holder.py"
    script.write_text(HOLDER, encoding="utf-8")
    holder = subprocess.Popen([sys.executable, "-I", str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True)
    try:
        port, pid = (int(n) for n in holder.stdout.readline().split())
        yield port, pid
    finally:
        holder.stdin.close()   # (it ends when its input does)
        try:
            holder.wait(timeout=10)
        except subprocess.TimeoutExpired:
            holder.kill()
            holder.wait(timeout=10)

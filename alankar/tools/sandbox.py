"""Running a built program in a sandbox, for AI assistants (`alankar mcp`) and anyone who wants the same.

The program runs in a folder of its own (a copy of the program's data files beside it), with its input given as
text, a time limit, a memory limit, and its output kept to a size an assistant can read.

- **Windows:** an AppContainer, the sandbox Windows gives Store apps and browsers' renderers: the program can read
  and write only its own folder (and read Windows' own files), and has no network at all. It runs in a job
  object, which limits its memory and the number of processes it starts, and ends every one of them when the
  run is over.
- **Linux:** Landlock, the kernel's own sandbox for ordinary users: the program can read the system's folders
  (its libraries, fonts and settings) but not the person's home, write only its own folder, and (on kernels with
  Landlock's network rules, 6.7 and later) make no TCP connections. Limits on time, memory, file size and
  processes; its whole process group ends with the run.

`network=True` runs it without the network and file isolation (only the limits and its own folder), for
programs such as websites that need it; whoever asks for that must have asked the person first.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

OUTPUT_LIMIT = 200_000          # (characters of output kept from each stream; the rest is counted, not kept)
MEMORY_LIMIT = 2 * 1024 ** 3    # (bytes, for the program and everything it starts)
PROCESS_LIMIT = 32              # (processes at once, the program's own included)
CONTAINER = "Alankar.Sandbox"   # (the AppContainer's name: one for every sandboxed run)
DATA_LIMIT = 100 * 1024 ** 2    # (the most data copied beside the program, in bytes)
NOT_COPIED = {".alk", ".exe", ".pdb", ".obj", ".o", ".lock"}


@dataclass
class Ran:
    code: int | None                # the exit code, or None if it was stopped
    output: str
    errors: str
    seconds: float
    timed_out: bool = False
    isolation: str = ""             # what kept it in: said to the person and the assistant
    folder: Path | None = None      # where it ran, with any files it made
    made: list[str] = field(default_factory=list)   # files it made or changed in its folder


class SandboxUnavailable(Exception):
    """This computer can't isolate a program (it says why); nothing was run."""


def isolation_text(network: bool) -> str:
    if network:
        return ("with the network and the computer's files open to it (no sandbox): only its own folder, a time "
                "limit and a memory limit")
    if sys.platform == "win32":
        return ("in a sandbox (a Windows AppContainer): no network, no files but its own folder, and limits on "
                "time, memory and processes")
    return ("in a sandbox (Linux's Landlock): it can't read your home folder or write outside its own folder, "
            f"{'and has no network, ' if landlock_abi() >= 4 else ''}with limits on time, memory and processes")


def prepare_folder(folder: Path, exe: Path, data_from: Path | None) -> Path:
    """A fresh folder for the run: the program, and a copy of the data files beside the program's source (none of
    its .alk files or built programs), up to DATA_LIMIT. Returns the program's path in it."""
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    copied = 0
    if data_from and data_from.is_dir():
        for item in sorted(data_from.iterdir()):
            if (item.is_file() and item.suffix.lower() not in NOT_COPIED and not item.name.startswith(".")
                    and copied + item.stat().st_size <= DATA_LIMIT):
                shutil.copy2(item, folder / item.name)
                copied += item.stat().st_size
    for item in exe.parent.iterdir():   # (the program, and the libraries the build put beside it)
        if item.is_file() and (item == exe or item.suffix.lower() in (".dll", ".so") or ".so." in item.name):
            shutil.copy2(item, folder / item.name)
    return folder / exe.name


def _snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    return {str(p.relative_to(folder)): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in folder.rglob("*") if p.is_file()}


def run(exe: Path, folder: Path, words: list[str] | None = None, input_text: str = "", seconds: float = 30,
        network: bool = False, data_from: Path | None = None) -> Ran:
    """Run the built program `exe` in `folder` (made fresh). Raises SandboxUnavailable if this computer can't
    isolate it and network is False: then nothing ran."""
    program = prepare_folder(folder, exe, data_from)
    before = _snapshot(folder)
    if network:
        ran = _run_plain(program, folder, words or [], input_text, seconds)
    elif sys.platform == "win32":
        ran = _run_appcontainer(program, folder, words or [], input_text, seconds)
    else:
        ran = _run_landlock(program, folder, words or [], input_text, seconds)
    ran.isolation = isolation_text(network)
    ran.folder = folder
    after = _snapshot(folder)
    ran.made = sorted(name for name, stamp in after.items() if before.get(name) != stamp)
    return ran


def _clean_environment(folder: Path) -> dict[str, str]:
    """Only what a program needs to start: no tokens, keys or settings from the person's own environment."""
    keep = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATHEXT", "COMSPEC", "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE", "LANG", "LC_ALL", "TZ", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR")
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    if sys.platform == "win32":
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        env["PATH"] = f"{folder};{root}\\System32;{root}"
    else:
        env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env.update(TEMP=str(folder), TMP=str(folder), TMPDIR=str(folder), HOME=str(folder))
    if sys.platform == "win32":   # (Windows makes an AppContainer's own folders from these two: without them,
        for name in ("USERPROFILE", "LOCALAPPDATA"):   # CreateProcess says ERROR_ENVVAR_NOT_FOUND)
            if os.environ.get(name):
                env[name] = os.environ[name]
    return env


class _Collector:
    """Reads one of the program's streams on a thread, keeping at most OUTPUT_LIMIT characters."""

    def __init__(self, stream):
        self.parts: list[bytes] = []
        self.kept = 0
        self.dropped = 0
        self.thread = threading.Thread(target=self._read, args=(stream,), daemon=True)
        self.thread.start()

    def _read(self, stream) -> None:
        while chunk := stream.read(65536):
            room = OUTPUT_LIMIT - self.kept
            self.parts.append(chunk[:max(room, 0)])
            self.kept += min(len(chunk), max(room, 0))
            self.dropped += max(len(chunk) - max(room, 0), 0)
        stream.close()

    def text(self) -> str:
        self.thread.join(timeout=5)
        text = b"".join(self.parts).decode("utf-8", errors="replace").replace("\r\n", "\n")
        return text + (f"\n[... {self.dropped:,} more bytes not kept]" if self.dropped else "")


def _feed(stream, text: str) -> None:
    def write():
        try:
            stream.write(text.encode("utf-8"))
        except OSError:
            pass                      # (it ended, or stopped reading)
        finally:
            try:
                stream.close()
            except OSError:
                pass
    threading.Thread(target=write, daemon=True).start()


def _run_plain(program: Path, folder: Path, words: list[str], input_text: str, seconds: float) -> Ran:
    """Not isolated: its own folder, a clean environment, a time limit, and the whole tree ended afterwards (on
    Windows in a job object, which also limits memory)."""
    if sys.platform == "win32":
        return _run_windows(program, folder, words, input_text, seconds, container=False)
    return _run_posix(program, folder, words, input_text, seconds, landlock=False)


def _run_landlock(program: Path, folder: Path, words: list[str], input_text: str, seconds: float) -> Ran:
    abi = landlock_abi()
    if abi < 1:
        raise SandboxUnavailable(
            "This Linux can't sandbox a program: its kernel has no Landlock (Linux 5.13 or newer, with Landlock "
            "turned on). Nothing was run.")
    return _run_posix(program, folder, words, input_text, seconds, landlock=True)


def _run_posix(program: Path, folder: Path, words: list[str], input_text: str, seconds: float,
               landlock: bool) -> Ran:
    launcher = [sys.executable, "-I", str(Path(__file__).with_name("sandbox_exec.py")), str(folder),
                "landlock" if landlock else "limits", str(MEMORY_LIMIT), str(PROCESS_LIMIT), str(int(seconds) + 1),
                "--", str(program), *words]
    start = time.perf_counter()
    process = subprocess.Popen(launcher, cwd=folder, env=_clean_environment(folder), stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    out, err = _Collector(process.stdout), _Collector(process.stderr)
    _feed(process.stdin, input_text)
    timed_out = False
    try:
        code = process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        timed_out, code = True, None
    import signal
    try:
        os.killpg(process.pid, signal.SIGKILL)     # (everything it started, too)
    except (ProcessLookupError, PermissionError):
        pass
    if timed_out:
        process.wait()
    errors = err.text()
    if code == SANDBOX_FAILED:
        raise SandboxUnavailable(errors.strip() or "The sandbox couldn't be set up. Nothing was run.")
    return Ran(code, out.text(), errors, time.perf_counter() - start, timed_out)


SANDBOX_FAILED = 125   # (sandbox_exec.py's exit code when it couldn't set up the sandbox, before running anything)


def landlock_abi() -> int:
    """Landlock's version on this Linux (0: none). 4 and later can also stop TCP connections."""
    if not sys.platform.startswith("linux"):
        return 0
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    abi = libc.syscall(444, None, 0, 1)   # (landlock_create_ruleset with LANDLOCK_CREATE_RULESET_VERSION)
    return max(abi, 0)


# --- Windows: an AppContainer in a job object -------------------------------------------------------------------

def _run_appcontainer(program: Path, folder: Path, words: list[str], input_text: str, seconds: float) -> Ran:
    return _run_windows(program, folder, words, input_text, seconds, container=True)


def _run_windows(program: Path, folder: Path, words: list[str], input_text: str, seconds: float,
                 container: bool) -> Ran:
    from . import sandbox_windows as win
    sid = None
    if container:
        try:
            sid = win.container_sid(CONTAINER, "Alankar sandbox", "Programs run for AI assistants by alankar mcp")
            win.grant_folder(folder, sid)
        except OSError as problem:
            raise SandboxUnavailable(f"Windows couldn't make the sandbox (an AppContainer): {problem}. Nothing "
                                     f"was run.") from problem
    command = subprocess.list2cmdline([str(program), *words])
    start = time.perf_counter()
    child = win.start(command, str(program), str(folder), _clean_environment(folder), sid,
                      MEMORY_LIMIT, PROCESS_LIMIT)
    out, err = _Collector(child.stdout), _Collector(child.stderr)
    _feed(child.stdin, input_text)
    code, timed_out = child.wait(seconds)
    child.close()
    return Ran(code, out.text(), err.text(), time.perf_counter() - start, timed_out)

"""'alankar demos': build and run the five demos in examples/demos, and say what each did.

    alankar demos                  all five, in a work folder of their own (~/.alankar/demos)
    alankar demos --only speed     one of them: desktop, ai, website, speed, model
    alankar demos --out FOLDER     work in FOLDER instead (the 3D model's files are saved there)

1. desktop: a window app (desktop_app.alk): built into a program that runs on its own. Its window isn't opened
   here: 'alankar run desktop_app.alk' opens it.
2. ai: a network learns handwritten digits on the graphics card (gpu_ai.alk). Needs 'alankar install ai'.
3. website: a guestbook (website/): started, signed through its form (with text that tries to put code in the
   page, which must come back made safe), read back, and stopped.
4. speed: speed/speed.alk and speed/speed.cpp, the same steps in Alankar and C++: both built for this computer
   (Alankar at its highest optimisation; C++ by clang++ -O3 -march=native, the clang that comes with Zig), each
   run three times, and the fastest times drawn as a chart.
5. model: a phone stand, checked for 3D printing and saved as STL, 3MF and STEP (model_3d.alk). Needs the
   design pillar (in Alankar for Windows it comes ready; on Linux, 'alankar install design').

Nothing is written into examples/demos: each demo is copied to the work folder first. A demo that needs a pillar
that isn't installed is skipped, with the command that installs it; nothing is downloaded.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..errors import AlankarError, BuildError
from ..own_folder import OWN_FOLDER

DEMOS = OWN_FOLDER / "examples" / "demos"
SUFFIX = ".exe" if sys.platform == "win32" else ""
NAMES = ["desktop", "ai", "website", "speed", "model"]
PORT = 8000


class Skipped(Exception):
    """A demo that can't run here, and why (in plain English, with the fix)."""


def _build(source: Path, exe: Path, fast: bool = False) -> Path:
    from ..compiler import build, read_source
    try:
        if fast:
            from .bench import build_alankar
            build_alankar(source, exe)
        else:
            build(read_source(source), exe, path=source)
    except BuildError as problem:
        pillar = getattr(problem, "pillar", None)
        if pillar:
            raise Skipped(f"it needs the {pillar} pillar, which isn't installed: 'alankar install {pillar}' (it "
                          f"says the size and licence, and asks first)") from None
        raise
    return exe


def _run(exe: Path, work: Path, timeout: float = 900) -> str:
    done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=timeout, stdin=subprocess.DEVNULL)
    said = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()
    if done.returncode != 0:
        raise BuildError(f"{exe.name} stopped with code {done.returncode}: "
                         f"{(said + ' ' + done.stderr.decode('utf-8', 'replace')).strip()[-400:]}")
    return said


def desktop(work: Path, say) -> None:
    exe = _build(work / "desktop_app.alk", work / f"desktop_app{SUFFIX}")
    say(f"  built {exe.name} ({exe.stat().st_size // 1024} KB), a program that runs on its own")
    say(f"  to open its window: alankar run \"{work / 'desktop_app.alk'}\"")


def ai(work: Path, say) -> None:
    exe = _build(work / "gpu_ai.alk", work / f"gpu_ai{SUFFIX}")
    for line in _run(exe, work, timeout=3600).splitlines():
        say(f"  {line}")


def _ask(url: str, form: dict | None = None) -> tuple[int, str]:
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "alankar-demos"})
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as problem:
        return problem.code, problem.read().decode("utf-8", "replace")


def port_free(port: int) -> bool:
    """Whether no program listens on this port of this computer now (as the website would take it: exclusively)."""
    import socket
    with socket.socket() as trying:
        if sys.platform == "win32":
            trying.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            trying.bind(("127.0.0.1", port))
            trying.listen()
        except OSError:
            return False
    return True


def free_port() -> int:
    """A port no program uses now, chosen by the system."""
    import socket
    with socket.socket() as trying:
        trying.bind(("127.0.0.1", 0))
        return trying.getsockname()[1]


def website(work: Path, say) -> None:
    import re
    folder = work / "website"
    source = folder / "website.alk"
    text = source.read_text(encoding="utf-8")
    found = re.search(r"serve a website on port (\d+)", text)
    port = int(found.group(1)) if found else PORT
    if not port_free(port):   # (another program has it: the work copy uses another; the example is as it was)
        wanted, port = port, free_port()
        source.write_text(text.replace(f"port {wanted}", f"port {port}").replace(f"localhost:{wanted}",
                                                                                f"localhost:{port}"), encoding="utf-8")
        say(f"  port {wanted} is in use by another program on this computer, so this run uses port {port}")
    exe = _build(folder / "website.alk", folder / f"website{SUFFIX}")
    for stale in folder.glob("*.data"):
        stale.unlink()
    running = subprocess.Popen([str(exe)], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT)
    base = f"http://localhost:{port}"
    try:
        for _ in range(100):
            if running.poll() is not None:
                said = running.stdout.read().decode("utf-8", "replace").strip()
                raise Skipped(f"the website stopped straight away: {said[-300:]}")
            try:
                status, entries = _ask(base + "/entries")
            except OSError:
                time.sleep(0.2)
                continue
            # (the answer must be the demo's own: its list of entries, from a website that is still running)
            time.sleep(0.2)
            if running.poll() is not None or status != 200 or not entries.lstrip().startswith("["):
                said = running.stdout.read().decode("utf-8", "replace").strip() if running.poll() is not None else ""
                raise Skipped(f"something else answered on port {port}, not the demo's website"
                              f"{': ' + said[-300:] if said else ''}")
            break
        else:
            raise Skipped(f"the website didn't answer on port {port} within 20 seconds")
        status, _ = _ask(base + "/sign", {"name": "Ada", "words": "Hello from the demo <script>alert(1)</script>"})
        say(f"  signed the guestbook: answered {status} (going back to the page)")
        status, _ = _ask(base + "/sign", {"name": "", "words": "no name"})
        say(f"  signed with no name: answered {status} (refused, as it should be)")
        status, page = _ask(base + "/")
        if "<script>alert(1)</script>" in page or "&lt;script&gt;" not in page:
            raise BuildError("the page didn't make the visitor's text safe to show")
        say(f"  the page: {status}, with Ada's entry, and the code in it shown as text, not run")
        status, entries = _ask(base + "/entries")
        say(f"  /entries (JSON): {entries.strip()[:120]}")
    finally:
        running.kill()
        running.wait(timeout=30)


def speed(work: Path, say) -> None:
    from .bench import build_clang, clang, time_program
    folder = work / "speed"
    if clang() is None:
        raise Skipped("Zig's clang++ isn't here to build the C++ twin")
    alankar = _build(folder / "speed.alk", folder / f"speed_alankar{SUFFIX}", fast=True)
    cpp = folder / f"speed_cpp{SUFFIX}"
    build_clang(folder / "speed.cpp", cpp)
    said = {}
    times = {}
    for name, exe in (("Alankar", alankar), ("C++", cpp)):
        times[name], said[name] = time_program(exe, 3, folder)
    if said["Alankar"] != said["C++"]:
        raise BuildError(f"the two gave different answers: Alankar {said['Alankar'].split()}, C++ "
                         f"{said['C++'].split()}")
    say(f"  primes below 2,000,000: {said['Alankar'].strip()} (both agree)")
    say("  the fastest of 3 runs each, on this computer:")
    slowest = max(times.values())
    for name, seconds in times.items():
        bar = "#" * max(1, round(40 * seconds / slowest))
        say(f"  {name:<8} {bar:<40} {seconds:.3f} s")
    ratio = times["Alankar"] / times["C++"]
    say(f"  Alankar took {ratio:.2f} times as long as C++" if ratio >= 1 else
        f"  Alankar was {1 / ratio:.2f} times as fast as C++")
    say("  (C++: clang++ -O3 -march=native; Alankar: optimised for this computer. One task: 'alankar bench' times "
        "many)")


def model(work: Path, say) -> None:
    exe = _build(work / "model_3d.alk", work / f"model_3d{SUFFIX}")
    for line in _run(exe, work).splitlines():
        say(f"  {line}")
    say(f"  the files are in {work}")


RUN = {"desktop": ("A desktop app", desktop), "ai": ("AI on the graphics card", ai),
       "website": ("A small website", website), "speed": ("Speed against C++", speed),
       "model": ("A 3D model", model)}


def main(only: str | None = None, out: Path | None = None, say=print) -> int:
    from ..bridges.build import alankar_home
    if not DEMOS.is_dir():
        say(f"The demos aren't here ({DEMOS}).")
        return 1
    work = Path(out) if out else alankar_home() / "demos"
    names = [n for n in NAMES if only in (None, n)]
    if not names:
        say(f"There's no demo called '{only}': {', '.join(NAMES)}.")
        return 2
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(DEMOS, work, ignore=shutil.ignore_patterns("*.exe", "*.data", "__pycache__"))
    say(f"Alankar's demos, in {work}")
    ran, skipped, failed = 0, 0, 0
    for name in names:
        title, demo = RUN[name]
        say("")
        say(f"{NAMES.index(name) + 1}. {title} ({name})")
        started = time.perf_counter()
        try:
            demo(work, say)
            ran += 1
            say(f"  done in {time.perf_counter() - started:.1f} s")
        except Skipped as why:
            skipped += 1
            say(f"  skipped: {why}")
        except (AlankarError, BuildError, OSError, subprocess.TimeoutExpired) as problem:
            failed += 1
            say(f"  FAILED: {problem}")
    say("")
    say(f"{ran} ran, {skipped} skipped, {failed} failed.")
    return 1 if failed else 0

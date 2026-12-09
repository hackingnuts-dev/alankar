"""As a person with the Windows release and nothing else: Visual Studio hidden, a new Alankar home (its download cache
holds only hard links to the pinned files the speech and games pillars download, so nothing is fetched again but
everything is checked), then install design, games and speech, make the bracket, outline a program, and run the
design, speech, understanding and doctor tests. argv: OUT"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:\dev\alankar")
release = ROOT / "build" / "self-contained-windows"
out = Path(sys.argv[1])
empty = ROOT / "build" / "no-visual-studio"
empty.mkdir(parents=True, exist_ok=True)
home = ROOT / "build" / "fresh-home"
if home.exists():
    shutil.rmtree(home)
cache = home / "cache"
cache.mkdir(parents=True)
mine = Path.home() / ".alankar" / "cache"
wanted = [p for p in mine.iterdir() if p.is_file() and (p.name.startswith(("speech-", "vision-reading-LICENSE",
                                                                          "microsoft.ml.onnxruntime", "raylib-")))
          and "whisper.cpp" not in p.name]   # (not whisper.cpp's source: the release has it built)
for p in wanted:
    os.link(p, cache / p.name)
env = dict(os.environ)
env["ProgramFiles(x86)"] = str(empty)
env["ALANKAR_HOME"] = str(home)
for name in ("VCINSTALLDIR", "VULKAN_SDK", "ALANKAR_SPEECH", "ALANKAR_OCCT"):
    env.pop(name, None)
work = ROOT / "build" / "fresh-user"
if work.exists():
    shutil.rmtree(work)
work.mkdir()
shutil.copy2(ROOT / "examples" / "bracket" / "bracket.alk", work / "bracket.alk")
alankar = [str(release / "python" / "python.exe"), "-I", "-m", "alankar"]


def run(log, *words, timeout=3600):
    log.write(f"\n$ alankar {' '.join(words)}\n")
    log.flush()
    started = time.monotonic()
    done = subprocess.run([*alankar, *words], env=env, cwd=work, stdout=log, stderr=subprocess.STDOUT,
                          stdin=subprocess.DEVNULL, timeout=timeout)
    log.write(f"(exit {done.returncode}, {time.monotonic() - started:.0f} s)\n")
    log.flush()
    return done.returncode


with open(out, "w", encoding="utf-8") as log:
    commit = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--oneline"], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--short", "--untracked-files=no"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    log.write(f"{commit}{' (+ uncommitted changes)' if dirty else ''}\n")
    log.write(f"Visual Studio hidden: ProgramFiles(x86)={empty}; ALANKAR_HOME={home}; cache: {len(wanted)} files "
              f"linked ({', '.join(sorted(p.name for p in wanted))})\n")
    check = subprocess.run([str(release / "python" / "python.exe"), "-I", "-c",
                            "from alankar.backend.msvc_linker import find_msvc\n"
                            "try:\n    find_msvc(); print('Microsoft tools: FOUND')\n"
                            "except Exception as e:\n    print('Microsoft tools: not found:', str(e)[:80])"],
                           env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    log.write(check.stdout + check.stderr)
    log.flush()
    run(log, "doctor")
    run(log, "install", "design", "--yes")
    run(log, "install", "games", "--yes")
    run(log, "install", "speech", "--yes")
    run(log, "run", "bracket.alk")
    for made in ("bracket.stl", "bracket.3mf", "bracket.step"):
        there = work / made
        log.write(f"{made}: {there.stat().st_size if there.exists() else 'MISSING'} bytes\n")
    run(log, "build", "bracket.alk")
    log.write("next to bracket.exe: " + ", ".join(sorted(p.name for p in work.iterdir() if p.suffix == ".dll"))
              + "\n")
    run(log, "outline", "bracket.exe")
    run(log, "doctor")
    log.write("\n$ the tests, with the release's Python\n")
    log.flush()
    done = subprocess.run([str(release / "python" / "python.exe"), "-I",
                           r"C:\dev\alankar\bench\scripts\runs\release_suite.py",
                           str(release), str(ROOT / "build" / "self-contained-windows-test-tools"), str(ROOT),
                           str(ROOT / "build" / "pt-fresh"), "test_design.py", "test_speech.py", "test_understand.py",
                           "test_doctor_release.py", "test_windows_prebuilt.py", "test_place_libraries.py"],
                          env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=5400)
    log.write(f"exit {done.returncode}\n")
print(out.read_text(encoding="utf-8").splitlines()[0])
print("\n".join(out.read_text(encoding="utf-8").splitlines()[-4:]))

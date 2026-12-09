"""Run tests with the Windows release's own Python, with Visual Studio hidden (ProgramFiles(x86) pointed at an empty
folder, where vswhere isn't): argv = OUT, then test files. Writes OUT, with the commit first."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\dev\alankar")
out = Path(sys.argv[1])
empty = ROOT / "build" / "no-visual-studio"
empty.mkdir(parents=True, exist_ok=True)
env = dict(os.environ)
env["ProgramFiles(x86)"] = str(empty)
env.pop("VCINSTALLDIR", None)
release = ROOT / "build" / "self-contained-windows"
with open(out, "w", encoding="utf-8") as log:
    commit = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--oneline"], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--short", "--untracked-files=no"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    log.write(f"{commit}{' (+ uncommitted changes)' if dirty else ''}\nVisual Studio hidden: ProgramFiles(x86)={empty}\n")
    log.flush()
    check = subprocess.run([str(release / "python" / "python.exe"), "-I", "-c",
                            "from alankar.backend.msvc_linker import find_msvc\n"
                            "try:\n    find_msvc(); print('Microsoft tools: FOUND')\n"
                            "except Exception as e:\n    print('Microsoft tools: not found:', str(e)[:80])"],
                           env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    log.write(check.stdout + check.stderr)
    log.flush()
    done = subprocess.run([str(release / "python" / "python.exe"), "-I",
                           r"C:\dev\alankar\bench\scripts\runs\release_suite.py",
                           str(release), str(ROOT / "build" / "self-contained-windows-test-tools"), str(ROOT),
                           str(ROOT / "build" / "pt-nobt"), *sys.argv[2:]],
                          env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=5400)
    log.write(f"exit {done.returncode}\n")
print(out.read_text(encoding="utf-8").splitlines()[0])
print("\n".join(out.read_text(encoding="utf-8").splitlines()[-4:]))

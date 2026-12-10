"""'alankar pack': add, list, check, remove and make packs (alankar/packs.py says what a pack is).

    alankar pack add shapes-1.0.0.alkpack     check its signature and files, say what it is, ask, then install it
    alankar pack add FOLDER --unsigned        an unsigned pack, installed only because it is asked for by name
    alankar pack list                         the installed packs, and whether each is still as it was installed
    alankar pack check [NAME]                 check them again, and run their tests
    alankar pack remove NAME [VERSION]
    alankar pack trust their.pub              trust another publisher's public key (it asks)
    alankar pack make FOLDER                  write the folder's pack.toml file list (then sign it with minisign)
    alankar pack zip FOLDER                   check the signed folder, and make NAME-VERSION.alkpack
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .. import packs
from ..packs import PackProblem


def _asker(yes: bool, can_ask: bool, say):
    """How to ask: None (yes was given), a function asking at the terminal, or False (nobody to ask)."""
    if yes:
        return None
    if not can_ask:
        return False

    def ask(question: str) -> bool:
        try:
            return input(f"{question} (yes or no) ").strip().lower() in ("y", "yes")
        except EOFError:
            return False
    return ask


def add(where: Path, unsigned: bool, yes: bool, can_ask: bool, say=print) -> int:
    ask = _asker(yes, can_ask, say)
    try:
        if ask is False:
            pack, signer = packs.examine(where, unsigned)
            for line in packs.describe(pack, signer):
                say(line)
            say(f"Nothing was installed: there is no one here to ask. To install it: alankar pack add \"{where}\""
                f"{' --unsigned' if unsigned else ''} --yes")
            return 1
        return 0 if packs.install(where, unsigned, ask, say) else 1
    except (PackProblem, OSError) as problem:
        say(f"The pack can't be installed: {problem}")
        return 1


def list_packs(say=print) -> int:
    found = packs.installed()
    if not found:
        say(f"No packs are installed (they are kept in {packs.packs_folder()}).")
        return 0
    for name, version, folder in found:
        problem = packs.problem_with(folder)
        try:
            record = (folder / packs.RECORD).read_text(encoding="utf-8")
            signer = next((line.split("=", 1)[1].strip().strip('"') for line in record.splitlines()
                           if line.startswith("signer")), "?")
        except OSError:
            signer = "?"
        say(f"  {name} {version}: " + (f"NOT USABLE: {problem}" if problem else f"as installed; signed by {signer}"))
    return 0


def run_tests(name: str, version: str, folder: Path, say=print) -> bool:
    """Run a pack's tests ('alankar test' on each). Each is copied to a folder of its own first, so nothing (a lock
    file, a built program) is written into the installed pack, which must stay exactly as it was installed."""
    import shutil
    import tempfile
    pack = packs.read_manifest((folder / packs.MANIFEST).read_bytes())
    ok = True
    for test in pack.tests:
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch) / Path(test).name
            shutil.copyfile(folder / test, copy)
            done = subprocess.run([sys.executable, "-I", "-m", "alankar", "test", str(copy), "--no-input"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  stdin=subprocess.DEVNULL, timeout=900, cwd=scratch)
        passed = done.returncode == 0
        ok = ok and passed
        say(f"    {'passed' if passed else 'FAILED'}: {test}")
        if not passed:
            for line in (done.stdout + done.stderr).strip().splitlines()[-8:]:
                say(f"      {line}")
    return ok


def check(name: str | None, say=print, tests: bool = True) -> int:
    found = [p for p in packs.installed() if name is None or p[0] == name]
    if not found:
        say("No packs are installed." if name is None else f"No {name} pack is installed.")
        return 0 if name is None else 1
    bad = 0
    for pack_name, version, folder in found:
        problem = packs.problem_with(folder)
        if problem:
            say(f"  {pack_name} {version}: NOT USABLE: {problem}")
            bad += 1
            continue
        say(f"  {pack_name} {version}: its signature and files are as installed")
        if tests and not run_tests(pack_name, version, folder, say):
            bad += 1
    return 1 if bad else 0


def main(action: str, target: str | None, version: str | None = None, unsigned: bool = False, yes: bool = False,
         can_ask: bool = False, say=print) -> int:
    try:
        if action == "add":
            return add(Path(target), unsigned, yes, can_ask, say)
        if action == "list":
            return list_packs(say)
        if action == "check":
            return check(target, say)
        if action == "remove":
            return packs.remove(target, version, say)
        if action == "trust":
            ask = _asker(yes, can_ask, say)
            if ask is False:
                say("Nothing changed: there is no one here to ask. To trust it: alankar pack trust "
                    f"\"{target}\" --yes")
                return 1
            return packs.trust(Path(target), ask, say)
        if action == "make":
            packs.make(Path(target), say)
            return 0
        if action == "zip":
            packs.zip_pack(Path(target), say=say)
            return 0
    except (PackProblem, OSError) as problem:
        say(f"Pack problem: {problem}")
        return 1
    say(__doc__)
    return 2

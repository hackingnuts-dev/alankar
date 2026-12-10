"""What an install of Alankar holds: every file it reads while it runs that isn't Python (the sentence table, board
and toolchain pins, and the C, C++ and JavaScript the bridges build or load) must be shipped by pyproject.toml's
package-data, and checked by 'alankar doctor'. An install from a wheel once left out the web, database and page
bridges' files, so websites, remembered records and pages failed only after installing."""

import fnmatch
import subprocess
import tomllib
from pathlib import Path

from alankar.tools import doctor

ROOT = Path(__file__).parents[1]
DOCUMENTS_ONLY = {"boards/README.md"}  # (read by people, not by Alankar)


def shipped_patterns() -> list[str]:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return config["tool"]["setuptools"]["package-data"]["alankar"]


def shipped(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) and name.count("/") == pattern.count("/")
               for pattern in shipped_patterns())


def test_every_file_alankar_reads_is_shipped():
    missing = [name for name in doctor.OWN_FILES if not shipped(name)]
    assert not missing, f"pyproject.toml's package-data leaves out: {missing}"


def test_every_file_that_isnt_python_is_known_to_the_doctor():
    if (ROOT / ".git").exists():
        tracked = subprocess.run(["git", "ls-files", "alankar"], capture_output=True, text=True, cwd=ROOT,
                                 check=True).stdout.splitlines()
    else:   # (a copy made by git archive, as on a clean computer: exactly the tracked files)
        tracked = [path.relative_to(ROOT).as_posix() for path in (ROOT / "alankar").rglob("*")
                   if path.is_file() and "__pycache__" not in path.parts]
    others = {name.removeprefix("alankar/") for name in tracked if not name.endswith(".py")}
    unknown = others - set(doctor.OWN_FILES) - DOCUMENTS_ONLY - {"bridges/science/sgp4/README.md"}
    assert not unknown, f"add these to doctor.OWN_FILES (and pyproject.toml), or to DOCUMENTS_ONLY: {unknown}"
    assert all((doctor.PACKAGE / name).is_file() for name in doctor.OWN_FILES)


def test_the_doctor_says_when_one_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "PACKAGE", tmp_path)
    (found,) = doctor.check_own_files()
    assert not found.ok and "weren't installed" in found.detail and "bridges/web/web_bridge.c" in found.detail
    assert "--force-reinstall" in found.fix
    monkeypatch.undo()
    (found,) = doctor.check_own_files()
    assert found.ok

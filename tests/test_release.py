"""The self-contained Alankar's builder (alankar/tools/release.py): its private Python is pinned, and it takes
exactly the packages Alankar runs with from the lock file, with their hashes."""

import tomllib
from pathlib import Path

from alankar.tools.release import LAUNCHER, PYTHON_PINNED, RUNTIME, SOURCE, _private_paths, runtime_requirements


def test_the_private_python_is_pinned_by_size_and_sha256():
    with open(PYTHON_PINNED, "rb") as f:
        windows = tomllib.load(f)["windows"]
    assert windows["url"].startswith("https://www.python.org/ftp/python/")
    assert windows["file"] == windows["url"].rsplit("/", 1)[1] and windows["version"] in windows["file"]
    assert windows["size"] > 1_000_000 and len(windows["sha256"]) == 64
    assert windows["version"].startswith("3.14.")   # (requirements.lock is for Python 3.14)


def test_only_the_packages_alankar_runs_with_are_taken_with_their_hashes():
    wanted = runtime_requirements(SOURCE / "requirements.lock")
    names = {line.split("==")[0].lower() for line in wanted.splitlines() if "==" in line}
    assert names == set(RUNTIME)
    assert not names & {"pytest", "numpy", "onnxruntime", "colorama"}   # (the tests' tools)
    assert wanted.count("--hash=sha256:") >= len(RUNTIME)


def test_the_test_tools_are_everything_else_and_never_in_the_release():
    from alankar.tools.release import test_tool_requirements
    tools = {line.split("==")[0].lower() for line in test_tool_requirements(SOURCE / "requirements.lock").splitlines()
             if "==" in line}
    assert {"pytest", "numpy", "onnxruntime"} <= tools and not tools & set(RUNTIME)


def test_the_private_python_looks_only_in_its_own_folder(tmp_path):
    (tmp_path / "python314._pth").write_text("python314.zip\n.\n\n# import site\n", encoding="utf-8")
    (tmp_path / "python314.zip").write_bytes(b"")
    _private_paths(tmp_path)
    lines = (tmp_path / "python314._pth").read_text(encoding="utf-8").splitlines()
    assert lines == ["python314.zip", ".", "Lib\\site-packages"]   # (and no 'import site')


def test_the_launcher_starts_the_private_python_ignoring_the_computers_settings():
    assert '"%~dp0python\\python.exe" -E -s -m alankar %*' in LAUNCHER

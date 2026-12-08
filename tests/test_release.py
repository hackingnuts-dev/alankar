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


def test_alankars_own_folder_is_its_source_or_the_releases(tmp_path):
    import alankar
    from alankar.own_folder import OWN_FOLDER, find
    source = Path(__file__).resolve().parents[1]
    if Path(alankar.__file__).resolve().parent == source / "alankar":   # (run from the source)
        assert OWN_FOLDER == source
    else:                                                               # (run with a release's Python)
        assert (OWN_FOLDER / "python") in Path(alankar.__file__).resolve().parents
        assert (OWN_FOLDER / "bench" / "sort_numbers.alk").is_file()
    windows = tmp_path / "Alankar"
    (windows / "python" / "Lib" / "site-packages" / "alankar").mkdir(parents=True)
    (windows / "alankar.cmd").write_text("", encoding="utf-8")
    assert find(windows / "python" / "Lib" / "site-packages" / "alankar") == windows
    linux = tmp_path / "alankar-linux"
    (linux / "python" / "lib" / "python3.14" / "site-packages" / "alankar").mkdir(parents=True)
    (linux / "bin").mkdir()
    (linux / "bin" / "alankar").write_text("", encoding="utf-8")
    assert find(linux / "python" / "lib" / "python3.14" / "site-packages" / "alankar") == linux
    # (an alankar command somewhere above, such as /usr/bin/alankar beside a pip install, isn't a release)
    usr = tmp_path / "usr"
    (usr / "lib" / "python3" / "site-packages" / "alankar").mkdir(parents=True)
    (usr / "bin").mkdir()
    (usr / "bin" / "alankar").write_text("", encoding="utf-8")
    assert find(usr / "lib" / "python3" / "site-packages" / "alankar") == usr / "lib" / "python3" / "site-packages"


def test_a_release_carries_benchs_programs_but_not_the_comparison_scripts():
    import pytest
    from alankar.tools.release import SOURCE, shipped_files
    if not (SOURCE / ".git").exists():
        pytest.skip("run with a release's Python: a release is made from Alankar's git checkout, not from a release")
    files = shipped_files()
    assert "bench/sort_numbers.cpp" in files and "bench/sort_numbers.alk" in files
    assert any(name.startswith("tests/parity/") for name in files) and "docs/reference/index.md" in files
    assert "requirements.lock" in files and "examples/booking/booking.alk" in files
    assert not [name for name in files if name.startswith("bench/scripts/")]


def test_a_prebuilt_bridge_is_found_by_the_name_the_release_gives_it(monkeypatch, tmp_path):
    import alankar.bridges.build as build
    from alankar.bridges.signals import BRIDGE, FLAGS
    monkeypatch.delenv("ALANKAR_TOOLCHAIN", raising=False)
    monkeypatch.setattr(build, "PREBUILT", tmp_path)
    shipped = tmp_path / build.prebuilt_name(BRIDGE, FLAGS)
    shipped.write_bytes(b"made by Microsoft's compiler at release time")
    assert build.microsofts_object(BRIDGE, FLAGS) == shipped
    assert build.prebuilt_name(BRIDGE, FLAGS) != build.prebuilt_name(BRIDGE, [*FLAGS, "/DOTHER"])


def test_a_release_records_alankar_with_what_it_needs_but_not_the_test_tools(tmp_path):
    import pytest
    from importlib import metadata
    from alankar.tools.release import SOURCE, _package_record
    if not (SOURCE / "pyproject.toml").is_file():
        pytest.skip("run with a release's Python: the record is made from the source's pyproject.toml")
    _package_record(tmp_path)
    [found] = metadata.distributions(path=[str(tmp_path)])
    assert found.metadata["Name"] == "alankar"
    needs = found.requires
    assert any(n.startswith("llvmlite") for n in needs) and any("ziglang==0.17.1" in n for n in needs)
    assert not any("pytest" in n or 'extra == "dev"' in n for n in needs)


def test_the_launcher_starts_the_private_python_ignoring_the_computers_settings():
    assert '"%~dp0python\\python.exe" -E -s -m alankar %*' in LAUNCHER

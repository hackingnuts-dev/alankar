"""Every program Alankar builds carries version information (backend/version_info.py), and every program the tests
and speed tests build is built inside the project, not the temporary folder (workfolders.py, tests/conftest.py)."""

import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from alankar.backend.version_info import About, resource_script, version_numbers
from alankar.compiler import build
from alankar.errors import AlankarError

PROJECT = Path(__file__).resolve().parents[1]
HELLO = 'show "hello"\n'


def version_info(exe: Path) -> dict[str, str]:
    """What Windows reads from a program's version information (as Explorer's Properties shows it)."""
    api = ctypes.WinDLL("version")
    size = api.GetFileVersionInfoSizeW(str(exe), None)
    assert size, "the program has no version information"
    data = ctypes.create_string_buffer(size)
    assert api.GetFileVersionInfoW(str(exe), 0, size, data)
    found = {}
    for key in ("CompanyName", "FileDescription", "FileVersion", "InternalName", "OriginalFilename",
                "ProductName", "ProductVersion", "Comments"):
        value, length = ctypes.c_wchar_p(), ctypes.c_uint()
        if api.VerQueryValueW(data, f"\\StringFileInfo\\040904B0\\{key}", ctypes.byref(value), ctypes.byref(length)):
            found[key] = value.value
    return found


@pytest.mark.windows_only("a program's name and version are kept in Windows programs (a version resource, which Explorer shows); Linux programs have no such place")
def test_a_program_says_its_name_and_version_by_default(tmp_path):
    exe = build(HELLO, tmp_path / "greeter.exe").exe
    info = version_info(exe)
    assert info["ProductName"] == info["FileDescription"] == info["InternalName"] == "greeter"
    assert info["OriginalFilename"] == "greeter.exe"
    assert info["FileVersion"] == info["ProductVersion"] == "1.0.0.0"
    assert info["Comments"].startswith("Made with Alankar ")
    assert "CompanyName" not in info  # (Alankar doesn't guess whose program it is)
    assert subprocess.run([str(exe)], capture_output=True).stdout.decode().strip() == "hello"


@pytest.mark.windows_only("a program's name and version are kept in Windows programs (a version resource, which Explorer shows); Linux programs have no such place")
def test_a_program_says_what_it_was_told(tmp_path):
    about = About(name='Space "Rocks"', company="Asha's Games", version="2.1",
                  description="A game of rocks — très rapide \\ fast")
    info = version_info(build(HELLO, tmp_path / "rocks.exe", about=about).exe)
    assert info["ProductName"] == 'Space "Rocks"' and info["CompanyName"] == "Asha's Games"
    assert info["FileDescription"] == "A game of rocks — très rapide \\ fast"
    assert info["FileVersion"] == info["ProductVersion"] == "2.1.0.0"


@pytest.mark.windows_only("a program's name and version are kept in Windows programs (a version resource, which Explorer shows); Linux programs have no such place")
def test_the_command_line_sets_it(tmp_path):
    program = tmp_path / "tool.alk"
    program.write_text(HELLO, encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "alankar.tools.cli", "build", str(program), "--name", "Tool",
                           "--company", "Example Ltd", "--version", "3.0.7", "--description", "A small tool"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    info = version_info(tmp_path / "tool.exe")
    assert (info["ProductName"], info["CompanyName"], info["FileVersion"], info["FileDescription"]) == \
        ("Tool", "Example Ltd", "3.0.7.0", "A small tool")


@pytest.mark.windows_only("a program's name and version are kept in Windows programs (a version resource, which Explorer shows); Linux programs have no such place")
def test_a_version_windows_cant_keep_is_a_mistake(tmp_path):
    assert version_numbers("1") == (1, 0, 0, 0) and version_numbers("1.2.3.4") == (1, 2, 3, 4)
    for wrong in ("1.x", "1.2.3.4.5", "70000", "", "v1"):
        with pytest.raises(AlankarError, match="isn't a version Windows can keep"):
            version_numbers(wrong)
    with pytest.raises(AlankarError, match="isn't a version"):
        build(HELLO, tmp_path / "never.exe", about=About(version="2.0-beta"))
    assert not (tmp_path / "never.exe").exists()


def test_the_resource_script_keeps_text_whole():
    script = resource_script(Path("a.exe"), About(description='say "hi"\nand\\go'))
    assert 'VALUE "FileDescription", "say ""hi"" and\\\\go\\0"' in script
    assert "CompanyName" not in script and "FILEVERSION 1,0,0,0" in script


def test_tests_build_inside_the_project_not_the_temporary_folder(tmp_path, monkeypatch):
    from alankar.workfolders import SETTING, new_work_folder, work_folder
    temporary = Path(tempfile.gettempdir()).resolve()
    for folder in (Path(os.environ[SETTING]), tmp_path.resolve()):
        assert folder.is_relative_to(PROJECT) and not folder.is_relative_to(temporary)
    made = new_work_folder("alankar-check-")
    assert made.parent == Path(os.environ[SETTING]) and made.exists()
    made.rmdir()
    with work_folder("alankar-check-") as work:
        assert work.is_relative_to(PROJECT)
    assert not work.exists()
    # (and `alankar run`, as a test uses it, builds there too)
    import alankar.tools.cli as cli
    seen, real = [], cli.build
    monkeypatch.setattr(cli, "build", lambda source, exe, **settings: seen.append(Path(exe)) or real(source, exe,
                                                                                                    **settings))
    assert cli._run(HELLO, tmp_path / "where.alk") == 0
    assert seen[0].is_relative_to(PROJECT) and not seen[0].exists()  # (removed afterwards)

def test_speed_tests_build_inside_the_project():
    from alankar.bridges.build import alankar_home
    from alankar.own_folder import OWN_FOLDER
    from alankar.tools.bench import BUILD_DIR, bench_folder
    if (OWN_FOLDER / "pyproject.toml").is_file():
        assert BUILD_DIR.is_relative_to(PROJECT)
    else:   # (run with a self-contained Alankar's Python: never inside its own, perhaps read-only, folder)
        assert BUILD_DIR.is_relative_to(alankar_home()) and not BUILD_DIR.is_relative_to(OWN_FOLDER)
    with bench_folder("check") as work:
        (work / "kept.txt").write_text("x")
    assert (work / "kept.txt").exists()  # (kept, so the programs it timed can be looked at)
    with bench_folder("check") as work:
        assert not (work / "kept.txt").exists()  # (emptied first)
    work.rmdir()

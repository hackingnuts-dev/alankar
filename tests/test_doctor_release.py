"""alankar doctor in a release: it checks only what the release needs, its own parts are fixed by the release
itself, other people's tools are never asked for, and CMake and Ninja (for OpenCASCADE and whisper.cpp on Linux)
are Alankar's own on-demand download."""

import hashlib
import sys
import zipfile

import pytest

from alankar.tools import doctor, install
from alankar.tools.doctor import Finding

ON_LINUX = sys.platform.startswith("linux")
OTHER_PEOPLES = ("pip install", "uv pip", "winget", "curl ", "npm", "cmake", "ninja", "nodejs", "code.visualstudio")


def test_a_releases_own_parts_are_fixed_by_the_release():
    found = doctor._reinstalled([Finding("ziglang", False, "it isn't installed", "python -m pip install ziglang"),
                                 Finding("llvmlite 0.50", True, "for compiling programs")])
    assert found[0].fix == doctor.reinstall_fix() and found[0].detail == "it isn't installed"
    assert "pip" not in found[0].fix and found[1].ok and found[1].fix == ""


def test_other_peoples_tools_are_shown_only_when_they_are_here():
    found = doctor._present_only([Finding("arduino-cli", False, "", "curl -fsSL ... | sh"),
                                  Finding("QEMU 10.1 with OVMF", True, "for 'alankar run for bare metal'")])
    assert [f.what for f in found] == ["QEMU 10.1 with OVMF"]


def test_a_release_checks_its_own_sections(monkeypatch):
    monkeypatch.setattr(doctor, "in_a_release", lambda: True)
    titles = [title for title, _ in doctor.sections_here()]
    assert titles[:2] == ["Python (Alankar's own)", "Alankar's files"]
    assert titles[-2:] == ["Building for other computers", "The editor"]
    checks = [check for _, check in doctor.sections_here()]
    # (its own parts, the other tools and the editor are checked through the release's wrappers)
    assert doctor.check_python not in checks and doctor.check_editor not in checks
    assert doctor.check_wsl not in checks   # (WSL is for Alankar's own tests)
    assert doctor.check_microsoft not in checks   # (no Build Tools: what Microsoft's compiler builds comes prebuilt)
    monkeypatch.setattr(doctor, "in_a_release", lambda: False)
    assert doctor.sections_here() is (doctor.LINUX_SECTIONS if ON_LINUX else doctor.SECTIONS)


def test_the_editor_and_other_tools_ask_for_nothing_in_a_release(monkeypatch):
    monkeypatch.setattr(doctor, "vscode", lambda: None)
    monkeypatch.setattr(doctor, "installed_extension", lambda folder=None: None)
    monkeypatch.setattr(doctor, "in_a_release", lambda: True)
    editor = dict(doctor.sections_here())["The editor"]
    assert editor() == []


@pytest.mark.skipif(not ON_LINUX, reason="OpenCASCADE for Linux, and its build's tools")
def test_shapes_on_linux_ask_for_no_build_tools():
    found = doctor.check_design_linux()
    assert len(found) == 1 and found[0].what.startswith("OpenCASCADE")
    assert all(word not in (f.fix + f.detail).lower() for f in found for word in OTHER_PEOPLES)


def test_cmake_and_ninja_are_pinned_to_the_files_the_lock_pins():
    pins = install.build_tools_pinned()
    lock = (install.Path(__file__).parents[1] / "requirements-linux-build.lock").read_text(encoding="utf-8")
    for name in ("cmake", "ninja"):
        pin = pins[name]
        assert f"{name}=={pin['version']}" in lock and f"sha256:{pin['sha256']}" in lock
        assert pin["url"].startswith("https://files.pythonhosted.org/") and pin["url"].endswith("/" + pin["file"])
        assert pin["size"] > 0 and "GPL" not in pin["licence"]


def _no_build_tools_here(monkeypatch, tmp_path):
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(install.sys, "executable", str(tmp_path / "python" / "bin" / "python3"))
    monkeypatch.setattr(install.shutil, "which", lambda name, *a, **k: None)


def test_cmake_and_ninja_are_downloaded_only_when_they_arent_here(monkeypatch, tmp_path):
    _no_build_tools_here(monkeypatch, tmp_path)
    needed = install.build_tools_downloads()
    pins = install.build_tools_pinned()
    assert [(d.name, d.size, d.sha256) for d in needed] == [
        (pins[n]["file"], pins[n]["size"], pins[n]["sha256"]) for n in ("cmake", "ninja")]
    said = []
    install.build_tools_said(said.append)
    assert len(said) == 1 and "CMake 4.5.1 for Linux (BSD-3-Clause)" in said[0]
    assert "Ninja 1.13.2 for Linux (Apache-2.0)" in said[0] and "31.41 MB" in said[0]
    monkeypatch.setattr(install.shutil, "which", lambda name, *a, **k: f"/usr/bin/{name}")
    assert install.build_tools_downloads() == []
    said.clear()
    install.build_tools_said(said.append)
    assert said == []


def _wheel(path, name, files):
    path = install.cache_folder() / path.name   # (where a download is kept)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for inside, (text, mode) in files.items():
            entry = zipfile.ZipInfo(inside)
            entry.external_attr = mode << 16
            z.writestr(entry, text)
    data = path.read_bytes()
    return install.Download(path.name, "https://example.invalid/" + path.name, len(data),
                            hashlib.sha256(data).hexdigest(), what=name)


@pytest.mark.skipif(not ON_LINUX, reason="the programs are made runnable as Linux does")
def test_a_wheel_gives_only_its_programs_and_cmakes_modules(monkeypatch, tmp_path):
    _no_build_tools_here(monkeypatch, tmp_path)
    cmake = _wheel(tmp_path / "cmake.whl", "cmake", {
        "cmake/__init__.py": ("print('not taken')", 0o644),
        "cmake/data/bin/cmake": ("#!/bin/sh\necho cmake version 4.5.1\n", 0o755),
        "cmake/data/share/cmake-4.5/Modules/CMakeDetermineCCompiler.cmake": ("# a module", 0o644),
        "cmake-4.5.1.dist-info/RECORD": ("", 0o644)})
    install._unpack_build_tool("cmake", cmake)
    folder = install.build_tools_folder() / "cmake"
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()) == [
        "bin/cmake", "share/cmake-4.5/Modules/CMakeDetermineCCompiler.cmake"]
    assert (folder / "bin" / "cmake").stat().st_mode & 0o111
    assert install._found_build_tool("cmake") == folder / "bin" / "cmake"


def test_a_wheel_with_a_name_that_climbs_out_is_refused(monkeypatch, tmp_path):
    _no_build_tools_here(monkeypatch, tmp_path)
    inside = install.build_tools_pinned()["ninja"]["inside"]
    bad = _wheel(tmp_path / "ninja.whl", "ninja", {f"{inside}../../../escaped": ("x", 0o644)})
    with pytest.raises(install.InstallError, match="unsafe name"):
        install._unpack_build_tool("ninja", bad)
    assert not (tmp_path / "escaped").exists()


@pytest.mark.skipif(not ON_LINUX, reason="the sound server of a Linux desktop")
def test_a_sound_server_is_found_by_its_socket_without_pactl(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))   # (no pactl)
    socket = tmp_path / "native"
    socket.write_text("")
    monkeypatch.setenv("PULSE_SERVER", f"unix:{socket}")
    found = doctor.sound_server_finding()
    assert found.ok and str(socket) in found.detail
    socket.unlink()
    found = doctor.sound_server_finding()
    assert not found.ok and found.fix == "" and "pulseaudio-utils" not in found.detail

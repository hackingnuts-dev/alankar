"""A Windows release comes with the design pillar (OpenCASCADE and the bridge to it), whisper.cpp and Microsoft's C++
runtime built, so a person's computer needs no Build Tools and no Vulkan SDK: what the release carries is found by
name (what it was built from, no folders), used instead of building anything, and said so."""

import sys
from pathlib import Path

import pytest

from alankar.bridges import build as bridges_build
from alankar.bridges import design
from alankar.errors import BuildError
from alankar.tools import doctor, install

pytestmark = pytest.mark.skipif(sys.platform.startswith("linux"), reason="the Windows release's prebuilt parts")


@pytest.fixture
def release(monkeypatch, tmp_path):
    """A release's bridges/prebuilt folder, empty, in place of this computer's."""
    prebuilt = tmp_path / "prebuilt"
    prebuilt.mkdir()
    monkeypatch.setattr(bridges_build, "PREBUILT", prebuilt)
    monkeypatch.delenv("ALANKAR_RECORD_PREBUILT", raising=False)
    return prebuilt


def _ship_design(prebuilt: Path) -> Path:
    folder = prebuilt / design.prebuilt_folder().name
    folder.mkdir()
    for name in ("alankar_design.dll", "alankar_design.lib", "TKernel.dll", *design.OCCT_LICENCES):
        (folder / name).write_bytes(b"made when the release was")
    runtime = prebuilt / "msvc-runtime-14.44.35112"
    runtime.mkdir()
    for name in ("vcruntime140.dll", "msvcp140.dll"):
        (runtime / name).write_bytes(b"Microsoft's")
    return folder


def test_the_names_say_what_they_are_built_from_and_no_folder():
    name = design.prebuilt_folder().name
    assert name.startswith(f"design-occt-{install.design_pinned()['occt']['version']}-")
    whisper = install.whisper_prebuilt_name()
    assert whisper.startswith(f"whisper-{install.speech_pinned()['whisper_cpp']['version']}-vulkan-")
    for text in (name, whisper):
        assert len(text.rsplit("-", 1)[1]) == 16 and "\\" not in text and "/" not in text


def test_the_design_pillar_a_release_carries_is_used_and_nothing_is_built(release, monkeypatch):
    folder = _ship_design(release)
    monkeypatch.setattr(bridges_build, "compile_once", lambda *a, **k: pytest.fail("nothing is built"))
    assert design.shipped() and install.occt_installed()
    assert design.bridge_library() == folder / "alankar_design.dll"
    assert design.runtime_folder() == release / "msvc-runtime-14.44.35112"
    said = []
    assert install.install_design(yes=True, say=said.append) == 0
    assert "came with Alankar, built: there is nothing to download or build" in said[0]
    found = doctor.check_design()
    assert all(f.ok for f in found) and "came with Alankar" in found[0].detail
    assert not any("CMake" in f.what or "Build Tools" in (f.fix or "") for f in found)


def test_in_a_release_a_missing_design_bridge_is_reported_never_built(release, monkeypatch):
    from alankar.bridges import linux
    monkeypatch.setattr(linux, "in_a_release", lambda: True)
    with pytest.raises(BuildError, match="should have come prebuilt with this release"):
        design.bridge_library()


def test_the_whisper_cpp_a_release_carries_is_used_and_its_source_isnt_downloaded(release):
    assert install.whisper_prebuilt() is None
    assert install.whisper_source_download().name in {d.name for d in install.speech_downloads()}
    shipped = release / install.whisper_prebuilt_name()
    (shipped / "lib").mkdir(parents=True)
    (shipped / "include").mkdir()
    for name in ("whisper.dll", "ggml.dll", "ggml-base.dll", "ggml-vulkan.dll", "ggml-cpu-haswell.dll", "LICENSE"):
        (shipped / name).write_bytes(b"built")
    assert install.whisper_prebuilt() == shipped
    assert install.whisper_source_download().name not in {d.name for d in install.speech_downloads()}
    assert all(f.what != "The Vulkan SDK (to build speech for the graphics card)" for f in doctor.check_speech())


def test_making_whisper_cpp_for_a_release_needs_the_vulkan_sdk(monkeypatch, tmp_path):
    monkeypatch.setattr(install, "vulkan_sdk", lambda: None)
    with pytest.raises(install.InstallError, match="needs the LunarG Vulkan SDK"):
        install.prebuild_whisper(tmp_path)


@pytest.mark.skipif(design.build_tools_runtime() is None, reason="Microsoft's C++ runtime comes with the Build Tools")
def test_a_release_keeps_microsofts_runtime_unchanged(tmp_path):
    from alankar.tools.release import _keep_microsofts_runtime
    _keep_microsofts_runtime(tmp_path, say=lambda _: None)
    kept = next(tmp_path.glob("msvc-runtime-*"))
    original = design.build_tools_runtime()
    assert kept.name == f"msvc-runtime-{original.parts[-3]}"
    assert sorted(p.name for p in kept.iterdir()) == sorted(p.name for p in original.iterdir())
    for dll in kept.glob("*.dll"):
        assert dll.read_bytes() == (original / dll.name).read_bytes()


def test_third_party_notices_go_with_a_release():
    from alankar.tools.release import SHIPPED
    from alankar.own_folder import OWN_FOLDER
    assert "THIRD_PARTY_NOTICES.md" in SHIPPED
    notices = (OWN_FOLDER / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for named in ("OpenCASCADE", "whisper.cpp", "Microsoft.VC143.CRT", "Capstone", "You may not modify these files",
                  "LGPL 2.1 with Open CASCADE's exception"):
        assert named in notices, named

"""The offline bundle: 'alankar bundle FOLDER' puts every pillar's pinned files in a folder; 'alankar install --from
FOLDER' checks each against its SHA-256, puts it in the cache and installs with downloading switched off."""

import hashlib
import os

import pytest

from alankar.tools import bundle, cli, install
from alankar.tools.install import Download, InstallError


def _file(name: str, text: bytes) -> Download:
    return Download(name, f"https://example.invalid/{name}", len(text), hashlib.sha256(text).hexdigest(), what=name)


FILES = {"games": [b"raylib source"], "vision": [b"onnx runtime", b"faces model"],
         "signals": [b"onnx runtime", b"birds model"]}
DOWNLOADS = {pillar: [_file(f"{text.decode().replace(' ', '-')}.bin", text) for text in texts]
             for pillar, texts in FILES.items()}


@pytest.fixture
def made(tmp_path, monkeypatch):
    """A bundle made from a cache that already holds the pinned files (so nothing is downloaded)."""
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "online"))
    monkeypatch.setattr(bundle, "PILLARS", tuple(FILES))
    monkeypatch.setattr(bundle, "pillar_downloads", lambda pillar, small=False: DOWNLOADS[pillar])
    for files, texts in ((DOWNLOADS[p], FILES[p]) for p in FILES):
        for download, text in zip(files, texts):
            download.cached.parent.mkdir(parents=True, exist_ok=True)
            download.cached.write_bytes(text)
    monkeypatch.setattr(install, "_fetch", lambda download, say: pytest.fail("nothing should be downloaded"))
    said = []
    assert bundle.make_bundle(tmp_path / "usb", yes=False, say=said.append, ask=lambda q: pytest.fail(q)) == 0
    return tmp_path / "usb", said


def test_a_bundle_holds_each_file_once_with_its_pin(made):
    folder, said = made
    listed = bundle.read_bundle(folder)
    names = sorted(f["name"] for f in listed["file"])
    assert names == ["birds-model.bin", "faces-model.bin", "onnx-runtime.bin", "raylib-source.bin"]
    shared = next(f for f in listed["file"] if f["name"] == "onnx-runtime.bin")
    assert shared["pillars"] == ["vision", "signals"] and len(shared["sha256"]) == 64
    assert all((folder / "files" / name).is_file() for name in names)
    assert any("0 bytes of it to download" in line for line in said)   # (all in the cache: it didn't ask)


def test_installing_from_it_checks_each_file_and_downloads_nothing(made, tmp_path, monkeypatch):
    folder, _ = made
    monkeypatch.undo()   # (the real _fetch: it must refuse by itself)
    monkeypatch.setattr(bundle, "PILLARS", tuple(FILES))
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "offline"))
    installed = []

    def install_main(what, yes=False, **_):
        installed.append((what, yes, os.environ.get(bundle.OFFLINE)))
        with pytest.raises(InstallError, match="isn't in the offline bundle"):
            install._fetch(_file("not-in-it.bin", b"x"), print)
        return 0

    monkeypatch.setattr(install, "main", install_main)
    assert bundle.install_from(folder, "vision", yes=True, say=lambda *a: None) == 0
    assert installed == [("vision", True, "1")]
    assert os.environ.get(bundle.OFFLINE) is None
    cache = tmp_path / "offline" / "cache"
    assert sorted(p.name for p in cache.iterdir()) == ["faces-model.bin", "onnx-runtime.bin"]


def test_a_changed_file_on_the_bundle_is_refused(made, tmp_path, monkeypatch):
    folder, _ = made
    (folder / "files" / "raylib-source.bin").write_bytes(b"raylib sourcf")   # (same size, other bytes)
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "offline"))
    monkeypatch.setattr(install, "main", lambda *a, **k: pytest.fail("nothing should be installed"))
    with pytest.raises(InstallError, match="isn't the file it lists"):
        bundle.install_from(folder, "games", say=lambda *a: None)
    assert not (tmp_path / "offline" / "cache" / "raylib-source.bin").exists()


def test_a_bundle_for_another_kind_of_computer_or_pillar_is_refused(made, monkeypatch):
    folder, _ = made
    with pytest.raises(InstallError, match="doesn't have the maps pillar"):
        bundle.install_from(folder, "maps", say=lambda *a: None)
    monkeypatch.setattr(bundle, "_system", lambda: "plan9-x64")
    with pytest.raises(InstallError, match="this computer is plan9-x64"):
        bundle.install_from(folder, say=lambda *a: None)


def test_every_pillar_s_files_are_pinned():
    """The real lists: each file has a size and a SHA-256, for every pillar 'alankar install' knows."""
    for pillar in bundle.PILLARS:
        files = bundle.pillar_downloads(pillar, small=True)
        assert files, pillar
        for download in files:
            assert download.size > 0 and len(download.sha256) == 64, (pillar, download.name)
    with pytest.raises(InstallError, match="no pillar called"):
        bundle.pillar_downloads("weather")


def test_the_commands():
    parsed = cli.make_parser().parse_args(["bundle", "E:/offline", "games", "ai", "--yes"])
    assert (parsed.pillars, parsed.yes) == (["games", "ai"], True)
    parsed = cli.make_parser().parse_args(["install", "--from", "E:/offline", "games"])
    assert str(parsed.bundle).replace("\\", "/") == "E:/offline" and parsed.what == "games"

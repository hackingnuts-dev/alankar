"""'alankar upgrade' (alankar/tools/upgrade.py): the signed list of versions, and switching an installed Alankar to
a new version only after it passes its own 'alankar doctor --core', keeping the one before.

tests/data/packs/versions.toml was signed by minisign 2.0.1 with a test key (test.pub there), whose secret key was
deleted after signing."""

import hashlib
import io
import shutil
import sys
import tarfile
from pathlib import Path

import pytest

from alankar.errors import BuildError
from alankar.tools import release, upgrade
from alankar.tools.upgrade import Download, Release, UpgradeProblem

DATA = Path(__file__).parent / "data" / "packs"
SYSTEM = upgrade.this_system()


@pytest.fixture
def home(tmp_path, monkeypatch):
    from alankar.bridges import signatures
    try:
        made = signatures.library_path()
    except BuildError as problem:
        pytest.skip(f"the signature check isn't built here: {problem}")
    folder = tmp_path / "home"
    copy = folder / "signatures" / signatures.prebuilt_name()
    copy.mkdir(parents=True)
    shutil.copy2(made, copy / made.name)
    monkeypatch.setenv("ALANKAR_HOME", str(folder))
    monkeypatch.delenv("ALANKAR_OFFLINE", raising=False)
    return folder


def quiet(*words, **how):
    pass


def test_versions_are_ordered_with_previews_before_their_release():
    order = ["0.1.0", "0.2.0-preview.1", "0.2.0-preview.2", "0.2.0", "0.10.0"]
    assert sorted(reversed(order), key=upgrade.version_order) == order
    with pytest.raises(UpgradeProblem, match="isn't a version"):
        upgrade.version_order("0.2")


def test_the_signed_list_is_read_only_with_the_right_key(home, tmp_path):
    url = (DATA / "versions.toml").as_uri()
    listed = upgrade.fetch_list(url, key=(DATA / "test.pub").read_text(encoding="utf-8"))
    assert [r.version for r in listed] == ["9.0.0"]
    assert listed[0].for_system("linux-x86_64").size == 1000
    with pytest.raises(UpgradeProblem, match="isn't signed with Alankar's key"):
        upgrade.fetch_list(url)             # (Alankar's own key: this list was signed with the test key)
    changed = tmp_path / "versions.toml"
    changed.write_bytes((DATA / "versions.toml").read_bytes().replace(b'"9.0.0"', b'"9.0.1"', 1))
    shutil.copy2(DATA / "versions.toml.minisig", tmp_path / "versions.toml.minisig")
    with pytest.raises(UpgradeProblem, match="isn't signed with Alankar's key"):
        upgrade.fetch_list(changed.as_uri(), key=(DATA / "test.pub").read_text(encoding="utf-8"))
    (tmp_path / "versions.toml.minisig").unlink()
    with pytest.raises(upgrade.CantCheck, match="Couldn't check for updates") as missing:
        upgrade.fetch_list(changed.as_uri(), key=(DATA / "test.pub").read_text(encoding="utf-8"))
    assert "versions.toml.minisig" in missing.value.reason   # (the reason is kept, for a line of its own)


def test_up_to_date_says_so_with_a_rocket_where_it_can_be_shown():
    assert upgrade.latest_text("0.1.1", "utf-8") == ("You're on the latest version (0.1.1). Alankar Sharma is working "
                                                     "on the next one! \N{ROCKET}")
    assert upgrade.latest_text("0.1.1", "cp1252") == ("You're on the latest version (0.1.1). Alankar Sharma is "
                                                      "working on the next one!")
    said = []
    assert upgrade.upgrade(Path("."), [_release("0.1.1")], "0.1.1", say=said.append) == 0
    assert said and said[0].startswith("You're on the latest version (0.1.1).")


def test_a_list_that_cant_be_read_is_said_kindly(home, monkeypatch, tmp_path):
    root = tmp_path / "Alankar"
    (root / "versions" / "0.1.1").mkdir(parents=True)
    (root / "current").write_text("0.1.1")
    monkeypatch.setattr(upgrade, "install_root", lambda own_folder=None: root)
    monkeypatch.setattr(upgrade, "fetch_list", lambda *a, **k: (_ for _ in ()).throw(
        upgrade.CantCheck("the list of versions couldn't be read from https://example: HTTP Error 404")))
    said = []
    assert upgrade.main(say=said.append) == 1
    assert said == ["Couldn't check for updates: no internet connection? Alankar Sharma is working on it.",
                    "  (the list of versions couldn't be read from https://example: HTTP Error 404)"]


def test_nothing_is_fetched_offline(home, monkeypatch):
    monkeypatch.setenv("ALANKAR_OFFLINE", "1")
    with pytest.raises(UpgradeProblem, match="Nothing is downloaded"):
        upgrade.fetch_list((DATA / "versions.toml").as_uri())


def _release(version, channel="stable", system=SYSTEM):
    return Release(version, channel, "2026-12-08", [f"changes in {version}"],
                   [Download(system, f"a-{version}.tar.xz", "https://example.invalid/x", 10, 20, "0" * 64, ["MIT"])])


def test_the_newest_for_this_system_and_channel():
    listed = [_release("0.2.0"), _release("0.3.0-preview.1", "preview"), _release("0.4.0", system="other-arm64")]
    assert upgrade.newest(listed, "0.1.0", False, SYSTEM).version == "0.2.0"
    assert upgrade.newest(listed, "0.1.0", True, SYSTEM).version == "0.3.0-preview.1"
    assert upgrade.newest(listed, "0.2.0", False, SYSTEM) is None
    with pytest.raises(UpgradeProblem, match="channel"):
        upgrade.read_list('[[version]]\nversion = "1.0.0"\nchannel = "nightly"\n')
    with pytest.raises(UpgradeProblem, match="isn't a file name"):
        upgrade.read_list('[[version]]\nversion = "1.0.0"\nchannel = "stable"\n[[version.file]]\nsystem = "x"\n'
                          'name = "../evil"\nurl = "u"\nsize = 1\nsha256 = "' + "0" * 64 + '"\n')


def _launcher(passes: bool) -> tuple[str, bytes]:
    """A stand-in for a version's own launcher: 'doctor --core' passes or fails."""
    if sys.platform == "win32":
        return "alankar.cmd", (f"@echo off\r\necho core checked\r\nexit /b {0 if passes else 1}\r\n").encode()
    return "bin/alankar", f"#!/bin/sh\necho core checked\nexit {0 if passes else 1}\n".encode()


def _installed(tmp_path) -> Path:
    root = tmp_path / "Alankar"
    release.installed_layout(root, "0.1.0", "windows" if sys.platform == "win32" else "linux")
    name, text = _launcher(True)
    (root / "versions" / "0.1.0" / name).parent.mkdir(parents=True)
    (root / "versions" / "0.1.0" / name).write_bytes(text)
    return root


def _archive(tmp_path, version: str, passes: bool = True) -> tuple[Path, Release]:
    packed = tmp_path / f"alankar-{version}-test.tar.xz"
    name, text = _launcher(passes)
    with tarfile.open(packed, "w:xz") as archive:
        for path, data in ((f"alankar/versions/{version}/{name}", text), (f"alankar/current", version.encode())):
            info = tarfile.TarInfo(path)
            info.size, info.mode = len(data), 0o755
            archive.addfile(info, io.BytesIO(data))
    digest = hashlib.sha256(packed.read_bytes()).hexdigest()
    return packed, Release(version, "stable", "2026-12-08", ["a test version"],
                           [Download(SYSTEM, packed.name, packed.as_uri(), packed.stat().st_size, 100, digest,
                                     ["Apache 2.0"])])


def test_an_upgrade_switches_only_after_the_new_version_s_check_and_keeps_the_old(home, tmp_path):
    root = _installed(tmp_path)
    assert upgrade.install_root(root / "versions" / "0.1.0") == root
    _, newer = _archive(tmp_path, "0.2.0")
    said = []
    assert upgrade.upgrade(root, [newer], "0.1.0", ask=None, say=lambda *w, **h: said.append(" ".join(map(str, w)))) == 0
    assert (root / "current").read_text() == "0.2.0" and (root / "previous").read_text() == "0.1.0"
    assert (root / "versions" / "0.1.0").is_dir() and (root / "versions" / "0.2.0").is_dir()
    assert "What changed:" in said and "  - a test version" in said
    assert upgrade.go_back(root, say=quiet) == 0
    assert (root / "current").read_text() == "0.1.0" and (root / "previous").read_text() == "0.2.0"


def test_a_new_version_that_fails_its_check_is_not_used(home, tmp_path):
    root = _installed(tmp_path)
    _, broken = _archive(tmp_path, "0.2.0", passes=False)
    assert upgrade.upgrade(root, [broken], "0.1.0", ask=None, say=quiet) == 1
    assert (root / "current").read_text() == "0.1.0" and not (root / "previous").exists()
    assert not (root / "versions" / "0.2.0").exists()


def test_a_download_that_doesn_t_match_the_signed_list_changes_nothing(home, tmp_path):
    root = _installed(tmp_path)
    _, newer = _archive(tmp_path, "0.2.0")
    newer.files[0].sha256 = "1" * 64
    assert upgrade.upgrade(root, [newer], "0.1.0", ask=None, say=quiet) == 1
    assert (root / "current").read_text() == "0.1.0" and not (root / "versions" / "0.2.0").exists()


def test_it_asks_and_a_no_or_nobody_to_ask_changes_nothing(home, tmp_path):
    root = _installed(tmp_path)
    _, newer = _archive(tmp_path, "0.2.0")
    asked = []
    assert upgrade.upgrade(root, [newer], "0.1.0", ask=lambda q: asked.append(q) or False, say=quiet) == 1
    assert asked == ["Upgrade to 0.2.0?"]
    assert upgrade.upgrade(root, [newer], "0.1.0", ask=False, say=quiet) == 1
    assert upgrade.upgrade(root, [newer], "0.1.0", check_only=True, say=quiet) == 0
    assert (root / "current").read_text() == "0.1.0" and not (root / "versions" / "0.2.0").exists()


def test_older_versions_are_removed_keeping_the_two_in_use(home, tmp_path):
    root = _installed(tmp_path)
    for version in ("0.2.0", "0.3.0"):
        _, newer = _archive(tmp_path, version)
        assert upgrade.upgrade(root, [newer], (root / "current").read_text(), ask=None, say=quiet) == 0
    assert sorted(p.name for p in (root / "versions").iterdir()) == ["0.2.0", "0.3.0"]


def test_alankar_from_its_source_says_to_use_git(home):
    said = []
    assert upgrade.main(say=said.append) == 1
    assert "git" in said[0]


def test_the_list_of_versions_is_written_from_the_archives(tmp_path):
    packed, _ = _archive(tmp_path, release.version())
    windows = packed.rename(tmp_path / f"alankar-{release.version()}-windows-x64.tar.xz")
    listed = release.versions_add(tmp_path / "versions.toml", "stable", [windows], ['the first "public" one'],
                                  "2026-12-20", say=quiet)
    (only,) = upgrade.read_list(listed.read_text(encoding="utf-8"))
    assert only.version == release.version() and only.changes == ['the first "public" one']
    entry = only.for_system("windows-x86_64")
    assert entry.size == windows.stat().st_size and entry.sha256 == hashlib.sha256(windows.read_bytes()).hexdigest()
    assert entry.url.endswith(f"/v{release.version()}/{windows.name}") and "Apache 2.0" in entry.licences
    with pytest.raises(BuildError, match="already lists"):
        release.versions_add(listed, "stable", [windows], [], "2026-12-20", say=quiet)


def test_an_installed_alankar_s_launchers(tmp_path):
    release.installed_layout(tmp_path / "w", "0.1.0", "windows")
    assert (tmp_path / "w" / "current").read_bytes() == b"0.1.0"
    assert b'versions\\%ALANKAR_IN_USE%\\python\\python.exe" -E -s -m alankar %*' in (tmp_path / "w" / "alankar.cmd").read_bytes()
    assert 'versions/$(cat "$here/../current")/bin/alankar' in release.INSTALLED_LINUX_LAUNCHER

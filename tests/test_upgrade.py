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
    monkeypatch.setattr(upgrade, "RETRY_PAUSES", (0, 0))   # (asked for again at once: the tests don't wait)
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


class _Server:
    """The release tagged 'versions' on this computer: each request for a file takes the next answer in its list
    (a status, or the bytes to give), the last answer repeated."""

    def __init__(self, answers: dict[str, list]):
        import http.server
        import threading
        self.answers, self.asked = answers, []
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.rsplit("/", 1)[-1]
                server.asked.append(name)
                queue = server.answers.get(name, [404])
                answer = queue.pop(0) if len(queue) > 1 else queue[0]
                if isinstance(answer, int):
                    self.send_error(answer)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *args):
                pass
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}/versions/versions.toml"

    def close(self):
        self.http.shutdown()
        self.http.server_close()


def test_a_list_missing_for_a_moment_is_asked_for_again(home):
    # (as while 'gh release upload --clobber' replaces it: a 404 for a few seconds, then the list)
    listed, signed = (DATA / "versions.toml").read_bytes(), (DATA / "versions.toml.minisig").read_bytes()
    key = (DATA / "test.pub").read_text(encoding="utf-8")
    server = _Server({"versions.toml": [404, listed], "versions.toml.minisig": [signed]})
    said = []
    try:
        assert [r.version for r in upgrade.fetch_list(server.url, key=key, say=said.append)] == ["9.0.0"]
    finally:
        server.close()
    assert said == ["The list of versions wasn't there (it may be being updated): asking again in 0 seconds..."]
    # (still missing after the pauses: said honestly, not as a missing internet connection)
    server = _Server({"versions.toml": [404]})
    try:
        with pytest.raises(upgrade.CantCheck) as missing:
            upgrade.fetch_list(server.url, key=key)
    finally:
        server.close()
    assert str(missing.value) == ("Couldn't check for updates: the list of versions wasn't there just now (it may "
                                  "be being updated). Try again in a minute.")
    assert "404" in missing.value.reason and server.asked.count("versions.toml") == 3
    assert "no internet" not in str(missing.value)


def test_a_new_list_with_its_old_signature_is_asked_for_again(home):
    # (the new list can be up before its new signature: the pair is read again)
    listed, signed = (DATA / "versions.toml").read_bytes(), (DATA / "versions.toml.minisig").read_bytes()
    key = (DATA / "test.pub").read_text(encoding="utf-8")
    changed = listed.replace(b'"9.0.0"', b'"9.0.1"', 1)
    server = _Server({"versions.toml": [changed, listed], "versions.toml.minisig": [signed]})
    said = []
    try:
        assert [r.version for r in upgrade.fetch_list(server.url, key=key, say=said.append)] == ["9.0.0"]
    finally:
        server.close()
    assert said == ["The list of versions didn't match its signature (it may be being updated): asking again in 0 "
                    "seconds..."]


def test_upgrade_says_any_character_where_its_output_can_t_show_it(home, monkeypatch, tmp_path):
    # (0.1.2's 'upgrade --check' with its output redirected stopped on the 0.1.3 list's "a ✕ on every Studio tab":
    # Python on Windows writes a file or pipe in cp1252, and an installed Alankar reads whatever the list says)
    import io
    root = tmp_path / "Alankar"
    (root / "versions" / "0.1.1").mkdir(parents=True)
    (root / "current").write_text("0.1.1")
    monkeypatch.setattr(upgrade, "install_root", lambda own_folder=None: root)
    newer = _release("0.1.2")
    newer.changes[:] = ["a ✕ on every Studio tab — and “quotes”…",
                        "中文 and \N{ROCKET}"]
    monkeypatch.setattr(upgrade, "fetch_list", lambda *a, **k: [newer])
    written = io.BytesIO()
    output = io.TextIOWrapper(written, encoding="cp1252", errors="strict", newline="\n")
    assert upgrade.main(check_only=True, say=lambda *words, **how: print(*words, **how, file=output)) == 0
    output.flush()
    text = written.getvalue().decode("cp1252")
    assert "Alankar 0.1.2 (stable, 2026-12-08) is available; this is 0.1.1." in text
    assert '  - a x on every Studio tab - and "quotes"...\n' in text and "  - ?? and \n" in text
    assert "To install it: alankar upgrade" in text
    assert upgrade.plain("café ✕", "cp1252") == "café x"   # (what it can show stays as it is)


class _FakeGitHub:
    """'gh' for the release tagged 'versions': its files by name, and after each change whether 'alankar upgrade'
    would have found the list (both names there)."""

    def __init__(self, files: dict[str, bytes]):
        self.files = {name: [i + 1, data] for i, (name, data) in enumerate(files.items())}
        self.next_id, self.done, self.whole = 100, [], []

    def __call__(self, command, **how):
        import json
        from types import SimpleNamespace
        words = command[1:]
        out = ""
        if words[:2] == ["api", "repos/o/r/releases/tags/versions"]:
            out = json.dumps({"assets": [{"name": n, "id": f[0]} for n, f in self.files.items()]})
        elif words[:2] == ["release", "download"]:
            folder = Path(words[words.index("-D") + 1])
            for word in words:
                if word.startswith("--pattern="):
                    (folder / word.removeprefix("--pattern=")).write_bytes(self.files[word.removeprefix("--pattern=")][1])
        elif words[:2] == ["release", "upload"]:
            paths = [w for w in words[3:] if w not in ("--repo", "o/r")]
            for path in paths:
                self.next_id += 1
                self.files[Path(path).name] = [self.next_id, Path(path).read_bytes()]
            self._changed(f"upload {', '.join(Path(p).name for p in paths)}")
        elif words[:3] == ["api", "-X", "PATCH"]:
            name = next(n for n, f in self.files.items() if f[0] == int(words[3].rsplit("/", 1)[1]))
            self.files[words[5].removeprefix("name=")] = self.files.pop(name)
            self._changed(f"rename {name} to {words[5].removeprefix('name=')}")
        elif words[:3] == ["api", "-X", "DELETE"]:
            name = next(n for n, f in self.files.items() if f[0] == int(words[3].rsplit("/", 1)[1]))
            del self.files[name]
            self._changed(f"delete {name}")
        else:
            raise AssertionError(f"unexpected gh {words}")
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    def _changed(self, what):
        self.done.append(what)
        self.whole.append("versions.toml" in self.files and "versions.toml.minisig" in self.files)


def test_a_new_list_is_swapped_in_with_no_more_gap_than_a_rename(home, tmp_path):
    key = (DATA / "test.pub").read_text(encoding="utf-8")
    folder = tmp_path / "new"
    folder.mkdir()
    for name in release.LIST_FILES:
        shutil.copy2(DATA / name, folder / name)
    github = _FakeGitHub({"versions.toml": b"the old list", "versions.toml.minisig": b"its old signature"})
    back = release.versions_publish(folder, repo="o/r", run=github, say=quiet, key=key)
    assert github.done == ["upload versions.toml.next, versions.toml.minisig.next",
                           "rename versions.toml to versions.toml.previous", "rename versions.toml.next to versions.toml",
                           "rename versions.toml.minisig to versions.toml.minisig.previous",
                           "rename versions.toml.minisig.next to versions.toml.minisig",
                           "delete versions.toml.previous", "delete versions.toml.minisig.previous"]
    assert github.whole == [True, False, True, False, True, True, True]   # (missing only between two renames)
    assert sorted(github.files) == ["versions.toml", "versions.toml.minisig"]
    assert (folder / "replaced" / "versions.toml").read_bytes() == b"the old list"   # (the old pair kept)
    assert (back / "versions.toml").read_bytes() == (DATA / "versions.toml").read_bytes()
    # (a list not signed with the key, or with a character an older Alankar can't print, isn't published)
    (folder / "versions.toml").write_bytes((DATA / "versions.toml").read_bytes() + b"# \xe2\x9c\x95\n")
    with pytest.raises(BuildError, match="isn't signed with Alankar's key"):
        release.versions_publish(folder, repo="o/r", run=github, say=quiet, key=key)


def test_versions_add_refuses_a_change_line_an_older_alankar_can_t_print(tmp_path):
    with pytest.raises(BuildError, match="plain letters"):
        release.versions_add(tmp_path / "versions.toml", "stable", [], ["a ✕ on every Studio tab"], "2026-12-16")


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

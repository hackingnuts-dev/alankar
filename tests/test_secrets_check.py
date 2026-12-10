"""No secret key is ever published (alankar/tools/secrets_check.py): the release builder refuses a repository or a
release that holds one. The keys here are made while the test runs (never committed): minisign's two kinds, as
minisign 2.0.1 writes them, and a PEM private key's outline. (Put together with join, not +: Python joins
constants written with + when it compiles, and this file's cached .pyc would then hold a key's marker.)"""

import base64
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from alankar.errors import BuildError
from alankar.own_folder import OWN_FOLDER
from alankar.tools import secrets_check


def _minisign_secret(kdf: bytes, kind: bytes = b"Ed") -> bytes:
    body = base64.b64encode(kind + kdf + b"B2" + bytes(150)).decode()
    tool = "minisign2" if kind == b"SL" else "minisign"
    return f"untrusted comment: {tool} {'encrypted ' if kdf != bytes(2) else ''}{'secret'} key\n{body}\n".encode()


@pytest.mark.parametrize("name,data", [
    ("alankar.key", b"anything"),
    ("minisign.key", b"anything"),
    ("release.pfx", b"anything"),
    ("notes.txt", _minisign_secret(b"Sc")),
    ("notes2.txt", _minisign_secret(bytes(2))),
    ("bare.txt", _minisign_secret(b"Sc").split(b"\n", 1)[1]),   # (the key's line alone)
    ("slh.txt", _minisign_secret(b"Sc", b"SL")),
    ("slh-bare.txt", _minisign_secret(bytes(2), b"SL").split(b"\n", 1)[1]),
    ("id.txt", "-".join(["", "", "", "", "", "BEGIN OPENSSH PRIVATE KEY", "", "", "", "", "\nAAAA\n"]).encode()),
    ("rsa.txt", "-".join(["", "", "", "", "", "BEGIN RSA PRIVATE KEY", "", "", "", "",   # (encrypted: its headers)
                          "\r\nProc-Type: 4,ENCRYPTED\r\nDEK-Info: AES-128-CBC,00FF\r\n\r\nMIIEpAIBAAKC\r\n"]).encode()),
])
def test_secret_keys_are_found(tmp_path, name, data):
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / name).write_bytes(data)
    with pytest.raises(BuildError, match="looks like a secret key") as found:
        secrets_check.check_folder(tmp_path)
    assert name in str(found.value) and "only the public key goes in" in str(found.value)


def test_code_that_only_names_a_private_key_s_marker_is_not_a_key(tmp_path):
    """As cryptography's ssh.py, which the mcp SDK brings: the marker as a constant, with no key after it."""
    marker = "-".join(["", "", "", "", "", "BEGIN OPENSSH PRIVATE KEY", "", "", "", "", ""])
    end = marker.replace("BEGIN", "END")
    (tmp_path / "ssh.py").write_text(f'_SK_START = b"{marker}"\n_SK_END = b"{end}"\n', encoding="utf-8")
    secrets_check.check_folder(tmp_path)


def test_public_keys_and_signatures_are_not_secret():
    data = OWN_FOLDER / "tests" / "data" / "signatures"
    assert secrets_check.secret_keys(sorted(data.iterdir())) == []


def test_alankar_s_repository_has_no_secret_key():
    if not (OWN_FOLDER / ".git").exists() or shutil.which("git") is None:
        pytest.skip("not Alankar's source (a release has no repository)")
    secrets_check.check_repository(OWN_FOLDER)


def test_a_committed_secret_key_stops_the_release(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("needs git")
    environment = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for words in (["init", "-q"], ["config", "core.autocrlf", "false"]):
        subprocess.run(["git", "-C", str(tmp_path), *words], check=True, timeout=60, stdin=subprocess.DEVNULL)
    (tmp_path / "README.md").write_text("hello\n")
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "signing").write_bytes(_minisign_secret(b"Sc"))
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True, timeout=60, stdin=subprocess.DEVNULL,
                   env=environment)
    with pytest.raises(BuildError, match="Alankar's repository has what looks like a secret key"):
        secrets_check.check_repository(tmp_path)


def test_the_release_builder_checks_both(tmp_path, monkeypatch):
    from alankar.tools import release
    checked = []
    monkeypatch.setattr(secrets_check, "check_repository", lambda source: checked.append("repository"))
    monkeypatch.setattr(secrets_check, "check_folder", lambda folder: checked.append(Path(folder)))
    release._no_secret_keys(tmp_path, say=lambda *a: None)
    assert checked == (["repository"] if (release.SOURCE / ".git").exists() else []) + [tmp_path]

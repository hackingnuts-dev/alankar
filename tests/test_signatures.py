"""Alankar's signature check (alankar/bridges/signatures): minisign Ed25519 signatures, checked with libsodium.
The signatures in tests/data/signatures were made by the real minisign 2.0.1 (its secret keys were test keys, made
without a password and deleted; only the public keys are kept)."""

import hashlib
import shutil
from pathlib import Path

import pytest

from alankar.bridges import signatures
from alankar.bridges.signatures import SignatureProblem

DATA = Path(__file__).parent / "data" / "signatures"
KEY = (DATA / "test.pub").read_text(encoding="utf-8")


def _copy(tmp_path, name: str) -> Path:
    made = tmp_path / name
    shutil.copy2(DATA / name, made)
    return made


def test_minisign_s_prehashed_signatures_are_accepted_with_their_trusted_comments():
    assert signatures.verify_file(DATA / "pack.toml", KEY) == "Alankar test pack 1.0.0"
    assert signatures.verify_file(DATA / "library.txt", KEY) == "Alankar test library"


def test_minisign_s_legacy_signatures_are_accepted():
    assert signatures.verify_file(DATA / "pack.toml", KEY, DATA / "pack.toml.legacy.minisig") == "legacy"


@pytest.mark.parametrize("name", ["pack.toml", "library.txt"])
def test_a_file_changed_by_one_bit_is_refused(tmp_path, name):
    file = _copy(tmp_path, name)
    _copy(tmp_path, name + ".minisig")
    data = bytearray(file.read_bytes())
    data[len(data) // 2] ^= 1
    file.write_bytes(bytes(data))
    with pytest.raises(SignatureProblem, match="doesn't match its signature"):
        signatures.verify_file(file, KEY)


def test_a_file_with_a_byte_added_is_refused(tmp_path):
    file = _copy(tmp_path, "pack.toml")
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(SignatureProblem, match="doesn't match"):
        signatures.verify(file, (DATA / "pack.toml.minisig").read_text(), KEY)


def test_a_changed_trusted_comment_is_refused():
    lines = (DATA / "pack.toml.minisig").read_text().splitlines()
    lines[2] = lines[2].replace("1.0.0", "9.9.9")
    with pytest.raises(SignatureProblem, match="trusted comment has been changed"):
        signatures.verify(DATA / "pack.toml", "\n".join(lines), KEY)


def test_a_changed_signature_is_refused():
    import base64
    lines = (DATA / "pack.toml.minisig").read_text().splitlines()
    raw = bytearray(base64.b64decode(lines[1]))
    raw[40] ^= 0x80
    lines[1] = base64.b64encode(bytes(raw)).decode()
    with pytest.raises(SignatureProblem, match="doesn't match"):
        signatures.verify(DATA / "pack.toml", "\n".join(lines), KEY)


def test_a_signature_from_another_key_is_refused():
    with pytest.raises(SignatureProblem, match="signed with another key"):
        signatures.verify_file(DATA / "pack.toml", KEY, DATA / "pack.toml.other.minisig")
    other = (DATA / "other.pub").read_text()
    assert signatures.verify_file(DATA / "pack.toml", other, DATA / "pack.toml.other.minisig") == "another key"


def test_a_key_that_claims_another_s_number_is_refused():
    """The key number only chooses the key: the check itself is the signature, with the key given."""
    test, other = signatures.public_key(KEY), signatures.public_key((DATA / "other.pub").read_text())
    pretender = signatures.PublicKey(test.key_id, other.key)
    with pytest.raises(SignatureProblem, match="doesn't match"):
        signatures.verify_file(DATA / "pack.toml", pretender)


def test_minisign_2_s_slh_dsa_keys_and_signatures_are_named_not_checked():
    with pytest.raises(SignatureProblem, match="isn't an Ed25519 one"):
        signatures.public_key((DATA / "slh-dsa.pub").read_text())
    with pytest.raises(SignatureProblem, match="minisig2"):
        signatures.verify(DATA / "pack.toml", (DATA / "pack.toml.minisig2").read_text(), KEY)


def test_no_signature_or_a_broken_one_is_refused(tmp_path):
    with pytest.raises(SignatureProblem, match="has no signature"):
        signatures.verify_file(_copy(tmp_path, "pack.toml"), KEY)
    with pytest.raises(SignatureProblem, match="isn't a minisign signature"):
        signatures.verify(DATA / "pack.toml", "nothing", KEY)
    with pytest.raises(SignatureProblem, match="isn't base64"):
        signatures.public_key("untrusted comment: x\nnot base64!")


def test_libsodium_s_blake2b_is_python_s(tmp_path):
    """The prehash is libsodium's BLAKE2b-512, read a part at a time; Python's hashlib has the same function."""
    big = tmp_path / "big"
    big.write_bytes(bytes(range(256)) * 9000)   # (more than two of the 1 MiB parts)
    for file in (big, DATA / "pack.toml"):
        assert signatures.blake2b_512(file) == hashlib.blake2b(file.read_bytes(), digest_size=64).digest()

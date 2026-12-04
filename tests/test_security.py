"""The security and encryption pillar: encryption with a password and for a public key, key pairs, signatures,
fingerprints, stored passwords and random secrets, through libsodium.

Checked against things that don't depend on libsodium: fingerprints against Python's hashlib and the FIPS 180-4
examples, signatures against an Ed25519 written from RFC 8032 in plain Python (tests/ed25519_check.py), files
against their bytes. The milestones: a file encrypted and decrypted back exactly, and a tampered signature
rejected.
"""

import base64
import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build, check_source
from alankar.errors import AlankarError

from ed25519_check import verify, verify_prehashed  # noqa: E402

pytestmark = pytest.mark.skipif(not __import__("alankar.tools.install", fromlist=["x"]).sodium_installed(),
                                reason="libsodium isn't installed (alankar install security)")


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def warnings(source) -> list[str]:
    return [str(w) for w in analyse(source).warnings]


def run(source, tmp_path, typed: str = "", name="program", ok=True) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], input=typed.encode(), capture_output=True, timeout=120, cwd=tmp_path)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def stops_with(source, tmp_path, typed: str = "", name="stops") -> str:
    """What a program says when it stops because something failed (with no 'try to' around it)."""
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], input=typed.encode(), capture_output=True, timeout=120, cwd=tmp_path)
    assert done.returncode != 0, "expected the program to stop"
    return (done.stdout + done.stderr).decode("utf-8", "replace")


def unbase64(text: str, label: str) -> bytes:
    assert text.startswith(label), text
    return base64.b64decode(text[len(label):])


# --- milestone 1: a file encrypted and decrypted back exactly --------------------------------------------------

def test_a_file_encrypted_with_a_password_decrypts_back_exactly(tmp_path):
    sizes = {"empty.bin": 0, "small.bin": 1000, "one chunk.bin": 65536, "chunks.bin": 3 * 65536 + 17}
    for name, size in sizes.items():
        (tmp_path / name).write_bytes(os.urandom(size))
    source = "ask \"Password?\" and call it password\n" + "".join(
        f'encrypt the file "{name}" with the password password\n'
        f'decrypt the file "{name}.locked" with the password password to "back {name}"\n' for name in sizes)
    run(source, tmp_path, typed="correct horse battery\n")
    for name, size in sizes.items():
        original, locked = (tmp_path / name).read_bytes(), (tmp_path / f"{name}.locked").read_bytes()
        assert (tmp_path / f"back {name}").read_bytes() == original, name
        assert locked[:8] == b"ALKENC\x01\x01"  # Alankar's, version 1, locked by a password
        # the salt, stream header and 17 bytes a chunk (one more chunk when the size is a whole number of chunks)
        chunks = max(1, -(-size // 65536))
        assert len(locked) == 8 + 16 + 16 + 24 + size + 17 * chunks
        assert original[:64] not in locked or size == 0


def test_decrypting_takes_locked_off_and_encrypting_again_gives_a_different_file(tmp_path):
    (tmp_path / "notes.txt").write_text("Dear diary", encoding="utf-8")
    run('ask "Password?" and call it password\n'
        'encrypt the file "notes.txt" with the password password\n'
        'encrypt the file "notes.txt" with the password password to "second.locked"\n'
        'delete the file "notes.txt"\n'
        'decrypt the file "notes.txt.locked" with the password password\n', tmp_path, typed="pw\n")
    assert (tmp_path / "notes.txt").read_text(encoding="utf-8") == "Dear diary"
    # a new random salt each time: the same file and password never encrypt the same way twice
    assert (tmp_path / "notes.txt.locked").read_bytes() != (tmp_path / "second.locked").read_bytes()


def test_a_wrong_password_or_a_changed_file_is_refused_and_nothing_is_written(tmp_path):
    data = os.urandom(150000)
    (tmp_path / "data.bin").write_bytes(data)
    run('ask "Password?" and call it password\nencrypt the file "data.bin" with the password password\n',
        tmp_path, typed="right\n", name="lock")
    locked = (tmp_path / "data.bin.locked").read_bytes()
    damaged = {
        "changed.locked": locked[:100] + bytes([locked[100] ^ 1]) + locked[101:],   # one bit of the first chunk
        "late.locked": locked[:-5] + bytes([locked[-5] ^ 0x80]) + locked[-4:],      # one bit of the last chunk
        "salt.locked": locked[:30] + bytes([locked[30] ^ 1]) + locked[31:],         # the salt
        "short.locked": locked[:-1],                                                # cut short
        "chunk gone.locked": locked[:64] + locked[64 + 65553:],                     # the first chunk taken out
        "longer.locked": locked + b"x",                                             # added to
        "not ours.locked": b"PK\x03\x04" + locked[4:],                              # not Alankar's
    }
    for name, content in damaged.items():
        (tmp_path / name).write_bytes(content)
    tries = "".join(f'try to decrypt the file "{name}" with the password password to "out {name}"; if that '
                    f'fails:\n    show "refused {name}"\n' for name in damaged)
    tries += ('try to decrypt the file "data.bin.locked" with the password "wrong" to "out wrong"; if that '
              'fails:\n    show "refused wrong"\n')
    shown = run('ask "Password?" and call it password\n' + tries, tmp_path, typed="right\n", name="unlock")
    assert shown[0].removeprefix("Password? ") == "refused changed.locked"
    assert shown[1:] == [f"refused {name}" for name in list(damaged)[1:]] + ["refused wrong"], shown
    said = stops_with('decrypt the file "data.bin.locked" with the password "wrong" to "out wrong"\n', tmp_path)
    assert "The password is wrong, or it was changed after it was encrypted" in said
    said = stops_with('ask "Password?" and call it p\ndecrypt the file "late.locked" with the password p to '
                      '"out late"\n', tmp_path, typed="right\n", name="late")
    assert "It was changed after it was encrypted, or part of it is missing" in said
    said = stops_with('ask "Password?" and call it p\ndecrypt the file "longer.locked" with the password p to '
                      '"out longer"\n', tmp_path, typed="right\n", name="longer")
    assert "It was changed after it was encrypted" in said  # (the last chunk no longer checks out)
    said = stops_with('decrypt the file "not ours.locked" with the password "x" to "out x"\n', tmp_path,
                      name="ours")
    assert "wasn't encrypted by Alankar" in said
    assert not [p.name for p in tmp_path.glob("out *")], "a refused file must leave nothing behind"
    assert not list(tmp_path.glob("*.part"))


def test_text_encrypted_with_a_password(tmp_path):
    shown = run('ask "Password?" and call it password\n'
                'secret is encrypt "Meet at noon. Ünïcode ✓" with the password password\n'
                'show secret\n'
                'show decrypt secret with the password password\n'
                'show secret is encrypt "Meet at noon. Ünïcode ✓" with the password password\n'
                'try to show decrypt secret with the password "nope"; if that fails:\n'
                '    show "refused"\n', tmp_path, typed="pw\n")
    assert shown[0].startswith("Password? alankar-encrypted:")
    assert shown[1] == "Meet at noon. Ünïcode ✓"
    assert shown[2] == "no"  # (a new salt each time)
    assert shown[3] == "refused"
    assert "isn't text encrypted by Alankar" in stops_with('show decrypt "hello" with the password "x"\n', tmp_path)


# --- key pairs, encrypting for someone, signing ---------------------------------------------------------------

def test_encrypting_for_a_public_key_and_decrypting_with_its_private_key(tmp_path):
    (tmp_path / "report.bin").write_bytes(os.urandom(70000))
    shown = run('ravi is a new key pair\n'
                'asha is a new key pair\n'
                'show ravi\'s public key\n'
                'show ravi\'s private key\n'
                'show ravi\n'
                'sealed is encrypt "for Ravi only" for ravi\'s public key\n'
                'show decrypt sealed with ravi\'s private key\n'
                'show decrypt sealed with ravi\n'
                'try to show decrypt sealed with asha; if that fails:\n'
                '    show "refused asha"\n'
                'try to show decrypt sealed with the password "x"; if that fails:\n'
                '    show "refused a password"\n'
                'encrypt the file "report.bin" for ravi\'s public key\n'
                'decrypt the file "report.bin.locked" with ravi to "report back.bin"\n'
                'try to decrypt the file "report.bin.locked" with asha to "asha.bin"; if that fails:\n'
                '    show "refused asha\'s file"\n', tmp_path)
    public = unbase64(shown[0], "alankar-public-key:")
    assert len(public) == 64  # an X25519 key to encrypt for, and an Ed25519 key to check signatures
    assert shown[1] == "a private key (hidden)"
    assert shown[2] == f"a key pair with public key {shown[0]} and private key a private key (hidden)"
    assert shown[3:5] == ["for Ravi only", "for Ravi only"]
    assert shown[5:] == ["refused asha", "refused a password", "refused asha's file"]
    assert (tmp_path / "report back.bin").read_bytes() == (tmp_path / "report.bin").read_bytes()
    assert not (tmp_path / "asha.bin").exists()
    assert (tmp_path / "report.bin.locked").read_bytes()[:8] == b"ALKENC\x01\x02"
    said = stops_with('ravi is a new key pair\nasha is a new key pair\n'
                      'show decrypt (encrypt "x" for ravi\'s public key) with asha\n', tmp_path)
    assert "wasn't encrypted for this private key's public key" in said
    said = stops_with('ravi is a new key pair\nshow decrypt (encrypt "x" for ravi\'s public key) with the password '
                      '"x"\n', tmp_path, name="password")
    assert "decrypted with their private key, not a password" in said
    assert "isn't a public key made by Alankar" in stops_with('show encrypt "x" for "my key"\n', tmp_path, name="pk")


def test_milestone_a_tampered_signature_is_rejected(tmp_path):
    (tmp_path / "contract.txt").write_bytes(b"I agree to pay 100 rupees.")
    (tmp_path / "forged.txt").write_bytes(b"I agree to pay 900 rupees.")
    shown = run('keys is a new key pair\n'
                'other is a new key pair\n'
                'message is "I agree to pay 100 rupees."\n'
                'signature is sign message with keys\'s private key\n'
                'show keys\'s public key\n'
                'show signature\n'
                'show the signature signature of message checks out with keys\'s public key\n'
                'show the signature signature of "I agree to pay 900 rupees." checks out with keys\'s public key\n'
                'show the signature signature of message checks out with other\'s public key\n'
                'show the signature "alankar-signature:AAAA" of message checks out with keys\'s public key\n'
                'filesig is sign the file "contract.txt" with keys\n'
                'show filesig is signature\n'
                'show the signature filesig of the file "contract.txt" checks out with keys\'s public key\n'
                'show the signature filesig of the file "forged.txt" checks out with keys\'s public key\n'
                'make sure the signature signature of message checks out with keys\'s public key\n', tmp_path)
    public, signature = unbase64(shown[0], "alankar-public-key:")[32:], unbase64(shown[1], "alankar-signature:")
    message = b"I agree to pay 100 rupees."
    assert shown[2:6] == ["yes", "no", "no", "no"]
    assert shown[6:9] == ["yes", "yes", "no"]  # the same bytes sign the same; a file's are its bytes
    # Checked by an Ed25519 that shares nothing with libsodium: a real Ed25519ph signature (RFC 8032) ...
    assert verify_prehashed(public, message, signature)
    # ... which no longer checks out when one bit of it, or of the message, changes
    tampered = bytes([signature[0] ^ 1]) + signature[1:]
    assert not verify_prehashed(public, message, tampered)
    assert not verify_prehashed(public, b"I agree to pay 900 rupees.", signature)
    # and the program itself rejects the tampered signature too
    shown = run(f'keys is a new key pair\nshow the signature "alankar-signature:'
                f'{base64.b64encode(tampered).decode()}" of "{message.decode()}" checks out with "{shown[0]}"\n'
                f'show the signature "{shown[1]}" of "{message.decode()}" checks out with "{shown[0]}"\n',
                tmp_path, name="tampered")
    assert shown == ["no", "yes"]


def test_the_independent_ed25519_agrees_with_rfc_8032():
    # RFC 8032, 7.1, test 1 (an empty message), so the checker the signatures are checked with is itself right
    public = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
    signature = bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e3970"
                              "1cf9b46bd25bf5f0595bbe24655141438e7a100b")
    assert verify(public, b"", signature)
    assert not verify(public, b"x", signature)


def test_a_private_key_saved_with_a_password_loads_again(tmp_path):
    shown = run('ask "Password?" and call it password\n'
                'keys is a new key pair\n'
                'save keys\'s private key to "me.key" with the password password\n'
                'again is the private key from "me.key" with the password password\n'
                'show the public key of again is keys\'s public key\n'
                'show decrypt (encrypt "hi" for keys\'s public key) with again\n'
                'try to show the private key from "me.key" with the password "wrong"; if that fails:\n'
                '    show "refused"\n', tmp_path, typed="pw\n")
    assert shown[0].endswith("yes") and shown[1:] == ["hi", "refused"]
    assert "This file isn't a private key saved by Alankar" in stops_with(
        'encrypt the file "me.key" with the password "pw" to "other.locked"\n'
        'show the private key from "other.locked" with the password "pw"\n', tmp_path)
    saved = (tmp_path / "me.key").read_bytes()
    assert saved[:8] == b"ALKENC\x01\x03"  # a saved private key: encrypted, never as it is
    assert len(saved) == 8 + 16 + 16 + 24 + 128 + 17


# --- fingerprints -----------------------------------------------------------------------------------------------

def test_fingerprints_match_python_and_fips_180_4(tmp_path):
    (tmp_path / "big.bin").write_bytes(os.urandom(3_000_000))
    texts = ["abc", "", "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", "Ünïcode ✓"]
    lines = "".join(f'show the SHA-256 of "{t}"\nshow the SHA-512 of "{t}"\nshow the SHA-1 of "{t}"\n'
                    f'show the MD5 of "{t}"\n' for t in texts)
    lines += 'show the SHA-256 of the file "big.bin"\nshow the SHA-512 of the file big.bin\n'
    lines += 'show the MD5 of the file "big.bin"\nshow the SHA-1 of the file "big.bin"\n'
    shown = run(lines, tmp_path)
    expected = []
    for t in texts:
        b = t.encode()
        expected += [hashlib.sha256(b).hexdigest(), hashlib.sha512(b).hexdigest(), hashlib.sha1(b).hexdigest(),
                     hashlib.md5(b).hexdigest()]
    big = (tmp_path / "big.bin").read_bytes()
    expected += [hashlib.sha256(big).hexdigest(), hashlib.sha512(big).hexdigest(), hashlib.md5(big).hexdigest(),
                 hashlib.sha1(big).hexdigest()]
    assert shown == expected
    # FIPS 180-4's own examples
    assert shown[0] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert shown[8] == "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"


def test_md5_and_sha1_are_warned_about_and_strict_mode_refuses_them():
    said = warnings('show the MD5 of "abc"\nshow the SHA-1 of "abc"\nshow the SHA-256 of "abc"\n')
    assert len(said) == 2 and "MD5 is broken" in said[0] and "SHA-1 is broken" in said[1]
    assert "MD5 is broken" in problem('use strict mode\nshow the MD5 of "abc"\n')
    with pytest.raises(AlankarError, match="SHA-1 is broken"):
        check_source('use strict mode\nshow the SHA-1 of the file "x.bin"\n')
    assert not analyse('use strict mode\nshow the SHA-256 of "abc"\n').problems


# --- stored passwords and random secrets -----------------------------------------------------------------------

def test_a_password_protected_for_storing_is_slow_salted_argon2id(tmp_path):
    shown = run('ask "Password?" and call it password\n'
                'stored is protect password for storing\n'
                'show stored\n'
                'show protect password for storing is stored\n'
                'show the password password matches stored\n'
                'show the password (password joined with "!") matches stored\n', tmp_path, typed="hunter2\n")
    stored = shown[0].removeprefix("Password? ")
    # Argon2id, version 19, 64 MB and 2 passes (libsodium's 'interactive' settings), a 16-byte salt, a 32-byte hash
    assert re.fullmatch(r"\$argon2id\$v=19\$m=65536,t=2,p=1\$[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}", stored), stored
    assert "hunter2" not in stored
    assert shown[1:4] == ["no", "yes", "no"]  # a new salt each time; only the right password matches
    assert "isn't a password protected for storing" in stops_with(
        'show the password "x" matches "plain text"\n', tmp_path)


def test_random_keys_and_passwords(tmp_path):
    shown = run('show a random key of 32 bytes\nshow a random key of 32 bytes\nshow a random key of 1 byte\n'
                'show a random password of 20 letters\nshow a random password of 12 characters\n', tmp_path)
    assert re.fullmatch(r"[0-9a-f]{64}", shown[0]) and re.fullmatch(r"[0-9a-f]{64}", shown[1])
    assert shown[0] != shown[1] and re.fullmatch(r"[0-9a-f]{2}", shown[2])
    assert re.fullmatch(r"[A-Za-z0-9]{20}", shown[3]) and re.fullmatch(r"[A-Za-z0-9]{12}", shown[4])
    assert "too easy to guess" in stops_with("n is 4\nshow a random password of n letters\n", tmp_path)
    assert "1 to 1024 bytes" in stops_with("n is 0\nshow a random key of n bytes\n", tmp_path, name="key")


# --- keeping secrets out of files and logs ---------------------------------------------------------------------

def test_a_private_key_is_never_written_to_a_file_or_a_record():
    said = problem('keys is a new key pair\nwrite keys\'s private key to the file key.txt\n')
    assert "never written to a file" in said and "save keys's private key" in said
    assert "never written to a file" in problem('keys is a new key pair\nwrite keys to the file key.txt\n')
    assert "never written to a record of what happens" in problem(
        'keep a record of what happens\nkeys is a new key pair\nrecord keys\n')
    assert not analyse('keys is a new key pair\nwrite keys\'s public key to the file key.txt\n').problems


def test_a_password_written_in_the_program_is_warned_about_and_strict_mode_refuses_it():
    said = warnings('secret is encrypt "hi" with the password "hunter2"\n')
    assert len(said) == 1 and "password is written in the program" in said[0]
    assert "password is written in the program" in problem(
        'use strict mode\nencrypt the file "a.txt" with the password "hunter2"\n')
    assert not warnings('ask "Password?" and call it p\nsecret is encrypt "hi" with the password p\n')


def test_values_of_the_wrong_kind_are_refused():
    assert "needs a private key" in problem('keys is a new key pair\nshow sign "hi" with "not a key"\n')
    assert "A public key is text" in problem('keys is a new key pair\nshow encrypt "hi" for keys\'s private key\n')
    assert "needs text" in problem('show encrypt 5 with the password "x"\n')


def test_names_that_are_ordinary_words_still_work():
    assert not analyse('sign is 1\nshow sign\nprotect is "x"\nshow protect\nencrypt is 2\nshow encrypt plus 1\n'
                       ).problems


def test_only_for_windows_for_now():
    from alankar.compiler import translate
    with pytest.raises(AlankarError, match="only be used in a program built for Windows"):
        translate(check_source('show the SHA-256 of "abc"\n'), target="web")

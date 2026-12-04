"""The security and encryption pillar's kinds of value and operations, and the bridge function each becomes.

    encrypt "my message" with the password p           text ("alankar-encrypted:..."), safe to keep or send
    decrypt secret with the password p                 the text again (a wrong password, or a change: a failure)
    keys is a new key pair                             keys's public key (text, to share), keys's private key
    encrypt "my message" for ravi's public key         only ravi's private key can decrypt it
    decrypt secret with keys's private key
    sign "my message" with keys's private key          a signature (text, "alankar-signature:...")
    the signature s of "my message" checks out with keys's public key           yes or no
    the SHA-256 of "abc", the SHA-256 of the file "photo.jpg"                   (and SHA-512; MD5 and SHA-1 warned)
    protect p for storing                              "$argon2id$...": keep this, never the password
    the password typed matches stored                  yes or no
    a random key of 32 bytes, a random password of 20 letters
    the private key from "me.key" with the password p, the public key of k

and the sentences:

    encrypt the file "notes.txt" with the password p             (to "notes.txt.locked", or 'to "other name"')
    decrypt the file "notes.txt.locked" with the password p      (to "notes.txt", or 'to "other name"')
    encrypt the file "notes.txt" for ravi's public key           decrypt the file "notes.txt.locked" with key
    save keys's private key to "me.key" with the password p      (encrypted: a private key is never kept as it is)

A private key is its own kind of value, which the program holds but never sees inside: 'show' writes "a private
key (hidden)", and the checker refuses to write one to a file, put it in a record of what happens, or join it to
text. Each operation is one call into the bridge (security_bridge.c, built into the program), with the shape of a
bridge call, as the system pillar's are, so the checker, the translator and the back end each need one rule for all
of them.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, OutsideKind, RecordKind
from ..outside import register_text

PRIVATE_KEY = OutsideKind("private key", "a private key")
KEY_PAIR = RecordKind("key pair", (("public key", Kind.TEXT), ("private key", PRIVATE_KEY)))
RECORDS = (KEY_PAIR,)

register_text("private key", "alk_sec_key_text")

# The fingerprints, by the number the bridge knows them by. MD5 and SHA-1 are broken: anyone can make two different
# files with the same one, so they only check old files against old fingerprints.
HASHES = {"sha-256": 0, "sha-512": 1, "sha-1": 2, "md5": 3}
BROKEN = {"sha-1": "SHA-1", "md5": "MD5"}
HASH_NAMES = {"sha-256": "SHA-256", "sha-512": "SHA-512", "sha-1": "SHA-1", "md5": "MD5"}

KEY = "a private key"   # takes: a private key, or a key pair (its private key is given)


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages


OPERATIONS = {
    "encrypt": Operation("alk_sec_encrypt", (Kind.TEXT, Kind.TEXT), Kind.TEXT, "encrypt ... with the password"),
    "decrypt": Operation("alk_sec_decrypt", (Kind.TEXT, Kind.TEXT), Kind.TEXT, "decrypt ... with the password"),
    "encrypt for": Operation("alk_sec_encrypt_for", (Kind.TEXT, Kind.TEXT), Kind.TEXT, "encrypt ... for"),
    "decrypt with key": Operation("alk_sec_decrypt_with_key", (Kind.TEXT, KEY), Kind.TEXT, "decrypt ... with"),
    "key pair": Operation("alk_sec_key_pair", (), KEY_PAIR, "a new key pair"),
    "public key": Operation("alk_sec_public_key", (KEY,), Kind.TEXT, "the public key of"),
    "load key": Operation("alk_sec_load_key", (Kind.TEXT, Kind.TEXT), PRIVATE_KEY,
                          "the private key from ... with the password"),
    "sign": Operation("alk_sec_sign", (Kind.TEXT, KEY), Kind.TEXT, "sign ... with"),
    "sign file": Operation("alk_sec_sign_file", (Kind.TEXT, KEY), Kind.TEXT, "sign the file ... with"),
    "check": Operation("alk_sec_check", (Kind.TEXT, Kind.TEXT, Kind.TEXT), Kind.YES_NO,
                       "the signature ... of ... checks out with"),
    "check file": Operation("alk_sec_check_file", (Kind.TEXT, Kind.TEXT, Kind.TEXT), Kind.YES_NO,
                            "the signature ... of the file ... checks out with"),
    "hash": Operation("alk_sec_hash", (Kind.TEXT, Kind.WHOLE), Kind.TEXT, "the SHA-256 of"),
    "hash file": Operation("alk_sec_hash_file", (Kind.TEXT, Kind.WHOLE), Kind.TEXT, "the SHA-256 of the file"),
    "protect": Operation("alk_sec_protect", (Kind.TEXT,), Kind.TEXT, "protect ... for storing"),
    "matches": Operation("alk_sec_password_matches", (Kind.TEXT, Kind.TEXT), Kind.YES_NO,
                         "the password ... matches"),
    "random key": Operation("alk_sec_random_key", (Kind.WHOLE,), Kind.TEXT, "a random key of ... bytes"),
    "random password": Operation("alk_sec_random_password", (Kind.WHOLE,), Kind.TEXT,
                                 "a random password of ... letters"),
    # (the sentences: the last value is where the file goes, "" for the usual name)
    "encrypt file": Operation("alk_sec_encrypt_file", (Kind.TEXT, Kind.TEXT, Kind.TEXT), None,
                              "encrypt the file ... with the password"),
    "decrypt file": Operation("alk_sec_decrypt_file", (Kind.TEXT, Kind.TEXT, Kind.TEXT), None,
                              "decrypt the file ... with the password"),
    "encrypt file for": Operation("alk_sec_encrypt_file_for", (Kind.TEXT, Kind.TEXT, Kind.TEXT), None,
                                  "encrypt the file ... for"),
    "decrypt file with key": Operation("alk_sec_decrypt_file_with_key", (Kind.TEXT, KEY, Kind.TEXT), None,
                                       "decrypt the file ... with"),
    "save key": Operation("alk_sec_save_key", (KEY, Kind.TEXT, Kind.TEXT), None,
                          "save ... to ... with the password"),
}

# Which value of each operation is a password (for the warning about passwords written in the program).
PASSWORD_AT = {"encrypt": 1, "decrypt": 1, "load key": 1, "protect": 0, "matches": 0, "encrypt file": 1,
               "decrypt file": 1, "save key": 2}


def security_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import SecurityStep, SecurityValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (SecurityValue, SecurityStep)):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from security_nodes(sentence.body)


def first_security_line(sentences):
    """The first line that uses the pillar (in taught sentences too), or None."""
    return next((node.line for node in security_nodes(sentences)), None)


def uses_security(sentences) -> bool:
    return first_security_line(sentences) is not None

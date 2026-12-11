"""No secret key is ever published: the release builder (and, from 0.1 on, publishing) refuses to go on if any
file in the repository or in the release is a secret key.

What counts: minisign's secret keys (Alankar's signing key is one: it stays outside the repository, on the owner's
computer and a USB drive), and any PEM or OpenSSH private key, PKCS #12 file, or file named as a key. Only the
public key (a .pub file) belongs in the repository.

    python -m alankar.tools.secrets_check [FOLDER ...]    (no folder: the files git tracks in Alankar's source)
"""

from __future__ import annotations

import base64
import re
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError

# (Every marker is put together here, not written out whole, so this file isn't found by its own check.)
# (a secret key's first line; a signature's says "signature from minisign secret key", and isn't one)
_MINISIGN_COMMENT = re.compile(("^untrusted" + " comment: " + r"(minisign2? )?(encrypted )?" + "secret" + r" key\r?$")
                               .encode(), re.MULTILINE | re.IGNORECASE)
# a minisign secret key's base64 line begins with its algorithms: "Ed" (Ed25519) or "SL" (minisign 2's SLH-DSA),
# the password's KDF ("Sc", scrypt, or nothing: unencrypted), and "B2" (its BLAKE2b checksum)
_MINISIGN_STARTS = tuple(base64.b64encode(kind + kdf + b"B2")[:8] for kind in (b"Ed", b"SL")
                         for kdf in (b"Sc", b"\0\0"))
# (a PEM or OpenSSH private key: the BEGIN line on a line of its own, any headers (an encrypted key's Proc-Type and
# DEK-Info), then its base64. Not code that only names the marker, as cryptography's ssh.py does.)
_PEM = re.compile(("^-----" + "BEGIN " + r"[A-Z0-9 ]*" + "PRIVATE" + r" KEY-----\r?\n"
                   + r"(?:[A-Za-z-]+: [^\r\n]*\r?\n)*(?:\r?\n)?" + r"[A-Za-z0-9+/=]{4,}\r?$").encode(), re.MULTILINE)
_NAMED = re.compile(r"(^|[._-])(minisign2?|secret|private|signing)[._-]?key$|\.(key|pfx|p12|sec|seckey)$",
                    re.IGNORECASE)
_LOOKED_AT = 1 << 20   # (a key is small: bigger files are only checked by name)


def is_secret_key(path: Path) -> str | None:
    """Why this file is a secret key, or None."""
    if _NAMED.search(path.name):
        return "its name is a key's"
    try:
        if path.stat().st_size > _LOOKED_AT:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if _MINISIGN_COMMENT.search(data):
        return "it is a minisign secret key"
    if any(line.strip().startswith(start) for start in _MINISIGN_STARTS for line in data.splitlines()[:3]):
        return "it is a minisign secret key"
    if _PEM.search(data):
        return "it holds a private key"
    return None


def tracked_files(source: Path) -> list[Path]:
    done = subprocess.run(["git", "-C", str(source), "ls-files", "-z"], capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=120)
    if done.returncode:
        raise BuildError(f"git couldn't list Alankar's files: {done.stderr.decode(errors='replace').strip()}")
    return [source / name for name in done.stdout.decode("utf-8").split("\0") if name]


def secret_keys(files) -> list[tuple[Path, str]]:
    return [(path, why) for path in files if path.is_file() and (why := is_secret_key(path))]


def refuse_secret_keys(files, where: str) -> None:
    found = secret_keys(files)
    if found:
        listed = "\n  ".join(f"{path} ({why})" for path, why in found)
        raise BuildError(f"Stopped: {where} has what looks like a secret key, and nothing with one is published:\n  "
                         f"{listed}\nA secret key stays outside the repository and the release (on the owner's "
                         f"computer and a USB drive); only the public key goes in. Take it out (and if it was ever "
                         f"committed or published, make a new key).")


def check_repository(source: Path) -> None:
    refuse_secret_keys(tracked_files(source), "Alankar's repository")


def check_folder(folder: Path) -> None:
    refuse_secret_keys(sorted(p for p in Path(folder).rglob("*") if p.is_file()), str(folder))


def main(argv: list[str] | None = None) -> int:
    from ..own_folder import OWN_FOLDER
    folders = sys.argv[1:] if argv is None else argv
    try:
        if folders:
            for folder in folders:
                check_folder(Path(folder))
        else:
            check_repository(OWN_FOLDER)
    except BuildError as problem:
        print(problem, file=sys.stderr)
        return 1
    print("No secret keys.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Alankar's own signature check, for packs and for 'alankar upgrade': minisign's Ed25519 signatures, checked with
libsodium (crypto_sign_ed25519_verify_detached, and BLAKE2b-512 for minisign's prehashed signatures). No
cryptography is written here: the file format is read in Python, and every check is libsodium's.

libsodium is built from the same pinned source as the security pillar (alankar/toolchain/security.toml), with
signatures.c, into one small library Alankar's Python loads: alankar_signatures.dll on Windows,
libalankar_signatures.so on Linux. A release carries it built (alankar/tools/release.py); from Alankar's source it
is built once, by Zig, from the cached libsodium source ('alankar install security' gets it).

The format (minisign's, https://jedisct1.github.io/minisign/):
- a public key: "Ed", its 8-byte key number, the 32-byte Ed25519 key, in base64 (after an untrusted comment line);
- a signature (.minisig): an untrusted comment; base64 of "Ed" or "ED", the key number, and the 64-byte signature
  of the file ("Ed") or of its BLAKE2b-512 hash ("ED", minisign's default); the trusted comment; and base64 of the
  64-byte signature of the file's signature followed by the trusted comment.
minisign 2's default SLH-DSA keys and .minisig2 signatures are not libsodium's: Alankar's key is made with
'minisign -G -E', an Ed25519 key.
"""

from __future__ import annotations

import base64
import ctypes
import functools
import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
SOURCE = HERE / "signatures.c"
BUILD = "2"   # (a new value builds the library again)
LINUX_TARGET = "x86_64-linux-gnu.2.28"   # (for the Python that loads it: glibc, the oldest Alankar supports)


class SignatureProblem(Exception):
    """A file that isn't signed by the key it should be, or a signature or key that can't be read."""


@dataclass(frozen=True)
class PublicKey:
    key_id: bytes
    key: bytes

    @property
    def number(self) -> str:   # (as minisign shows it)
        return self.key_id[::-1].hex().upper()


@dataclass(frozen=True)
class Signature:
    prehashed: bool
    key_id: bytes
    signature: bytes
    trusted_comment: str
    global_signature: bytes


def _lines(text: str) -> list[str]:
    return [line.rstrip("\r") for line in text.strip().split("\n")]


def _base64(text: str, what: str) -> bytes:
    try:
        return base64.b64decode(text.strip(), validate=True)
    except ValueError as problem:
        raise SignatureProblem(f"The {what} isn't base64: {problem}.") from None


def public_key(text: str) -> PublicKey:
    """A minisign public key: the whole .pub file, or only its base64 line."""
    lines = [line for line in _lines(text) if line and not line.startswith("untrusted comment:")]
    if len(lines) != 1:
        raise SignatureProblem("That isn't a minisign public key: it should be one line of base64 (after an "
                               "'untrusted comment:' line).")
    raw = _base64(lines[0], "public key")
    if raw[:2] != b"Ed":
        raise SignatureProblem("That public key isn't an Ed25519 one: minisign 2 makes SLH-DSA keys unless asked for "
                               "Ed25519 ('minisign -G -E'), and Alankar checks Ed25519 signatures, with libsodium.")
    if len(raw) != 42:
        raise SignatureProblem(f"That public key is {len(raw)} bytes, and a minisign Ed25519 key is 42.")
    return PublicKey(raw[2:10], raw[10:])


def signature(text: str) -> Signature:
    """A minisign signature (a .minisig file's text)."""
    lines = _lines(text)
    if len(lines) != 4 or not lines[0].startswith("untrusted comment:") or \
            not lines[2].startswith("trusted comment: "):
        raise SignatureProblem("That isn't a minisign signature: it should be four lines (an untrusted comment, the "
                               "signature, the trusted comment, and the comment's signature). A .minisig2 file is "
                               "minisign 2's SLH-DSA kind, which Alankar doesn't check: sign with 'minisign -S -E'.")
    raw = _base64(lines[1], "signature")
    if len(raw) != 74 or raw[:2] not in (b"Ed", b"ED"):
        raise SignatureProblem("That signature isn't a minisign Ed25519 one (74 bytes, beginning 'Ed' or 'ED').")
    whole = _base64(lines[3], "trusted comment's signature")
    if len(whole) != 64:
        raise SignatureProblem("The trusted comment's signature should be 64 bytes.")
    return Signature(raw[:2] == b"ED", raw[2:10], raw[10:], lines[2][len("trusted comment: "):], whole)


def verify(file: Path, signature_text: str, key: PublicKey | str) -> str:
    """Check that the file is exactly the one the key's owner signed, and that the trusted comment is theirs too.
    Returns the trusted comment; anything else raises SignatureProblem, and the file mustn't be used."""
    key = key if isinstance(key, PublicKey) else public_key(key)
    signed = signature(signature_text)
    if signed.key_id != key.key_id:
        raise SignatureProblem(f"{Path(file).name} was signed with another key (number "
                               f"{signed.key_id[::-1].hex().upper()}), not this one ({key.number}).")
    library = sodium()
    if signed.prehashed:
        message = blake2b_512(Path(file))
    else:
        message = Path(file).read_bytes()
    if library.alankar_ed25519_verify(signed.signature, message, len(message), key.key) != 0:
        raise SignatureProblem(f"{Path(file).name} doesn't match its signature: it has been changed, or it wasn't "
                               f"signed with this key ({key.number}). Don't use it.")
    comment = signed.trusted_comment.encode("utf-8")
    both = signed.signature + comment
    if library.alankar_ed25519_verify(signed.global_signature, both, len(both), key.key) != 0:
        raise SignatureProblem(f"{Path(file).name}'s trusted comment has been changed since it was signed. Don't use "
                               f"the file.")
    return signed.trusted_comment


def verify_file(file: Path, key: PublicKey | str, signature_file: Path | None = None) -> str:
    """verify, with the signature in file.minisig (or signature_file)."""
    path = signature_file or Path(str(file) + ".minisig")
    if not path.is_file():
        raise SignatureProblem(f"{Path(file).name} has no signature beside it ({path.name}).")
    return verify(file, path.read_text(encoding="utf-8"), key)


def blake2b_512(file: Path) -> bytes:
    """The file's BLAKE2b-512 hash, by libsodium, a part at a time."""
    library = sodium()
    size, align = library.alankar_blake2b_state_bytes(), library.alankar_blake2b_state_alignment()
    room = ctypes.create_string_buffer(size + align)
    state = ctypes.c_void_p(ctypes.addressof(room) + (-ctypes.addressof(room)) % align)
    if library.alankar_blake2b_start(state, 64) != 0:
        raise SignatureProblem("libsodium couldn't start a BLAKE2b hash.")
    with open(file, "rb") as f:
        while part := f.read(1 << 20):
            library.alankar_blake2b_add(state, part, len(part))
    out = ctypes.create_string_buffer(64)
    if library.alankar_blake2b_finish(state, out, 64) != 0:
        raise SignatureProblem("libsodium couldn't finish a BLAKE2b hash.")
    return out.raw


# --- the library -------------------------------------------------------------------------------------------------

def _windows() -> bool:
    from ...platforms import on_linux
    return not on_linux()


def library_file_name() -> str:
    return "alankar_signatures.dll" if _windows() else "libalankar_signatures.so"


def prebuilt_name() -> str:
    """The library's folder, named for what it is made from, so a release's copy is used only by the same Alankar."""
    from ...tools.install import security_pinned
    made = hashlib.sha256(SOURCE.read_bytes())
    made.update(f"{security_pinned()['libsodium_source']['sha256']} {_target()} {BUILD}".encode())
    return f"signatures-{security_pinned()['libsodium_source']['version']}-{made.hexdigest()[:16]}"


def _prebuilt_folder() -> Path:
    if _windows():
        from ..build import PREBUILT
        return PREBUILT
    from ..linux import PREBUILT
    return PREBUILT


def _target() -> str:
    if _windows():
        from ...backend.zig_windows import TARGET
        return TARGET
    return LINUX_TARGET


def library_path() -> Path:
    """Where the library is: a release's own copy, otherwise one built from Alankar's source (built if need be)."""
    shipped = _prebuilt_folder() / prebuilt_name() / library_file_name()
    from ..linux import RECORD, in_a_release
    if shipped.is_file() and not os.environ.get(RECORD):
        return shipped
    if in_a_release():
        raise BuildError(f"Alankar's signature check ({library_file_name()}) should have come with this release, and "
                         f"it isn't in {shipped.parent}. Install Alankar again.")
    from ..build import alankar_home
    made = alankar_home() / "signatures" / prebuilt_name() / library_file_name()
    if not made.is_file():
        build_library(made.parent)
    if os.environ.get(RECORD):   # (the release builder: a copy for the release, with libsodium's licence)
        there = Path(os.environ[RECORD]) / prebuilt_name()
        there.mkdir(parents=True, exist_ok=True)
        shutil.copy2(made, there / made.name)
        shutil.copy2(HERE.parent / "security" / "LICENSE-libsodium", there / "LICENSE-libsodium")
    return made


def build_library(folder: Path, say=lambda *a, **k: None) -> Path:
    """libsodium from its pinned source (already in the cache, checked), and signatures.c, into one library."""
    from ...tools import install
    from ..linux import zig
    download = install.sodium_source_download()
    if not (download.cached.is_file() and download.cached.stat().st_size == download.size):
        raise BuildError("Alankar's signature check is built from libsodium's source, which isn't downloaded yet. "
                         "Run 'alankar install security' (it says how big the download is and asks first).")
    install.check_file(download, download.cached)
    work = folder.with_name(folder.name + ".building")
    if work.exists():
        shutil.rmtree(work)
    windows = _windows()
    sodium = work / "libsodium"
    install._build_sodium(download, say, sodium, _target(), "Windows" if windows else "Linux",
                          install.SODIUM_WINDOWS_DEFINES if windows else install.SODIUM_DEFINES,
                          file_defines=install.SODIUM_WINDOWS_FILE_DEFINES if windows else None,
                          extra_flags=[] if windows else ["-fPIC"])
    out = work / library_file_name()
    system = ["-ladvapi32", "-lbcrypt"] if windows else ["-lpthread"]
    done = subprocess.run([*zig(), "cc", "-target", _target(), "-shared", "-O2", "-g0", "-s", "-fvisibility=hidden",
                           "-DSODIUM_STATIC=1", f"-I{sodium / 'include'}", str(SOURCE),
                           str(sodium / "lib" / "libsodium.a"), *system, "-o", str(out)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise BuildError(f"Zig couldn't build Alankar's signature check:\n{done.stdout}{done.stderr}".strip())
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out, folder / out.name)
    shutil.rmtree(work)
    return folder / out.name


@functools.cache
def sodium() -> ctypes.CDLL:
    library = ctypes.CDLL(str(library_path()))
    library.alankar_sodium_init.restype = ctypes.c_int
    library.alankar_ed25519_verify.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulonglong, ctypes.c_char_p]
    library.alankar_ed25519_verify.restype = ctypes.c_int
    library.alankar_blake2b_state_bytes.restype = ctypes.c_size_t
    library.alankar_blake2b_state_alignment.restype = ctypes.c_size_t
    library.alankar_blake2b_start.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    library.alankar_blake2b_add.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_ulonglong]
    library.alankar_blake2b_finish.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    if library.alankar_sodium_init() < 0:
        raise SignatureProblem("libsodium couldn't start.")
    return library

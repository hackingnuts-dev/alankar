"""The owner's public key: is it a minisign Ed25519 key, does Alankar's own check (libsodium) accept the owner's
test signature, and does it refuse the same file changed?"""
import os
import sys
from pathlib import Path

sys.path.insert(0, "C:/dev/alankar")
from alankar.bridges import signatures

public = Path("C:/dev/alankar/alankar/toolchain/alankar-signing.pub")
hello = Path(os.environ["TEMP"]) / "hello.txt"
key = signatures.public_key(public.read_text(encoding="utf-8"))
print(f"public key: Ed25519, key number {key.number}, {len(key.key)} bytes")
signed = signatures.signature((hello.with_name("hello.txt.minisig")).read_text(encoding="utf-8"))
print(f"signature: {'prehashed (ED)' if signed.prehashed else 'legacy (Ed)'}, key number "
      f"{signed.key_id[::-1].hex().upper()}")
print("verified, trusted comment:", repr(signatures.verify_file(hello, key)))
changed = Path(sys.argv[1]) / "hello-changed.txt"
changed.write_bytes(hello.read_bytes() + b"!")
try:
    signatures.verify(changed, hello.with_name("hello.txt.minisig").read_text(encoding="utf-8"), key)
    print("CHANGED FILE ACCEPTED")
except signatures.SignatureProblem as problem:
    print("changed copy refused:", problem)
changed.unlink()

"""Check a release folder's signatures with Alankar's own check (libsodium), as 'alankar upgrade' will: every file
that has a .minisig, against the project's public key in the repository; then a changed copy must be refused.

    python verify_release_signatures.py FOLDER
"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from alankar.bridges import signatures  # noqa: E402

folder = Path(sys.argv[1])
public = Path(__file__).resolve().parents[3] / "alankar" / "toolchain" / "alankar-signing.pub"
key = signatures.public_key(public.read_text(encoding="utf-8"))
print(f"key: {public.name}, Ed25519, key number {key.number}")
print("library:", signatures.library_path())
signed = sorted(p for p in folder.iterdir() if p.is_file() and not p.name.endswith(".minisig"))
problems = 0
for file in signed:
    try:
        print(f"verified  {file.name}: trusted comment {signatures.verify_file(file, key)!r}")
    except signatures.SignatureProblem as problem:
        problems += 1
        print(f"REFUSED   {file.name}: {problem}")
with tempfile.TemporaryDirectory() as scratch:   # (one byte changed in a copy of the smallest file)
    smallest = min(signed, key=lambda p: p.stat().st_size)
    changed = Path(scratch) / smallest.name
    data = smallest.read_bytes()
    changed.write_bytes(data[:10] + bytes([data[10] ^ 1]) + data[11:])
    shutil.copy(str(smallest) + ".minisig", str(changed) + ".minisig")
    try:
        signatures.verify_file(changed, key)
        problems += 1
        print(f"CHANGED COPY ACCEPTED: {smallest.name}")
    except signatures.SignatureProblem as problem:
        print(f"a changed copy of {smallest.name} is refused: {problem}")
print(f"{len(signed)} files, {problems} problems")
sys.exit(1 if problems else 0)

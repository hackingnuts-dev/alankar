"""Check minisign 2.0.1's own downloads against its author's published Ed25519 key, with Alankar's check."""
import sys
import time
from pathlib import Path

sys.path.insert(0, "C:/dev/alankar")
from alankar.bridges import signatures

KEY = "RWQf6LRCGA9i53mlYecO4IzT51TGPpvWucNSCh1CBM0QTaLn73Y7GFO3"
folder = Path(sys.argv[1])
start = time.perf_counter()
print("library:", signatures.library_path(), f"({time.perf_counter() - start:.1f} s)")
for name in ("minisign-2.0.1-win64.zip", "minisign-2.0.1-linux.tar.gz"):
    print(name, "->", signatures.verify_file(folder / name, KEY))
data = (folder / "minisign-2.0.1-win64.zip").read_bytes()
bad = folder.parent / "tampered.zip"
bad.write_bytes(data[:1000] + bytes([data[1000] ^ 1]) + data[1001:])
try:
    signatures.verify(bad, (folder / "minisign-2.0.1-win64.zip.minisig").read_text(), KEY)
    print("TAMPERED ACCEPTED")
except signatures.SignatureProblem as problem:
    print("tampered refused:", problem)
bad.unlink()

"""The secret-key check on everything in Alankar's folder: the files git tracks, and every file it doesn't (ignored
ones too: .venv, build, node_modules), with alankar-signing.pub as it will be committed."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "C:/dev/alankar")
from alankar.tools.secrets_check import check_repository, secret_keys

source = Path("C:/dev/alankar")
check_repository(source)
print("tracked files: no secret keys")
listed = subprocess.run(["git", "-C", str(source), "ls-files", "-z", "--others"], capture_output=True,
                        stdin=subprocess.DEVNULL, timeout=600).stdout.decode("utf-8").split("\0")
files = [source / name for name in listed if name]
found = secret_keys(files)
print(f"untracked and ignored files: {len(files)} looked at, secret keys: {found or 'none'}")
pub = source / "alankar" / "toolchain" / "alankar-signing.pub"
print("alankar-signing.pub:", secret_keys([pub]) or "not a secret key")

#!/bin/bash
# Real minisign secret keys (unencrypted test keys, Ed25519 and SLH-DSA), shown to the secret-key check, then deleted.
set -u
M="$HOME/.alankar/minisign/2.0.1/minisign-win64/x86_64/minisign.exe"
S="C:/dev/alankar/bench/scripts/runs/real-keys"
rm -rf "${S:?}"; mkdir -p "${S:?}"
timeout 60 "$M" -G -E -W -p "$S/ed.pub" -s "$S/ed-secret" < /dev/null > /dev/null
timeout 60 "$M" -G -W -p "$S/slh.pub" -s "$S/slh-secret" < /dev/null > /dev/null
head -c 60 "$S/ed-secret"; echo; head -c 60 "$S/slh-secret"; echo
cd /c/dev/alankar && timeout 60 .venv/Scripts/python -I -c "
import sys; from pathlib import Path
from alankar.tools.secrets_check import is_secret_key
for name in sys.argv[1:]:
    print(Path(name).name, '->', is_secret_key(Path(name)))
" "$S/ed-secret" "$S/slh-secret" "$S/ed.pub" "$S/slh.pub"
rm -rf "${S:?}"

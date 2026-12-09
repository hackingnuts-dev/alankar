#!/bin/bash
# libsodium for Linux, in Ubuntu's own ~/.alankar (no sudo)
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/sodium.txt
cd /mnt/c/dev/alankar || exit 2
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
{ time "$HOME/.venvs/alankar/bin/python" -m alankar install security --yes; } > "$OUT" 2>&1
echo "exit $?" >> "$OUT"
ls -la "$HOME/.alankar/libsodium/1.0.22-linux/lib" >> "$OUT" 2>&1

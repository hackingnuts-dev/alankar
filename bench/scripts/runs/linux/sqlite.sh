#!/bin/bash
# SQLite's source for Linux programs, in Ubuntu's own ~/.alankar (no sudo)
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/sqlite.txt
cd /mnt/c/dev/alankar || exit 2
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
{ time "$HOME/.venvs/alankar/bin/python" -m alankar install records --yes; } > "$OUT" 2>&1
echo "exit $?" >> "$OUT"

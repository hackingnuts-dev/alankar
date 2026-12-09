#!/bin/bash
# The whole suite on a Linux-native clone of the last commit: Linux's own file system, its default temporary
# folders (test-output in the clone), nothing shared with Windows.
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/clone_suite.txt
CLONE="$HOME/alankar-clone"
rm -rf "$CLONE"
git clone -q -b self-contained /mnt/c/dev/alankar "$CLONE" > "$OUT" 2>&1 || { echo "clone failed" >> "$OUT"; exit 2; }
cd "$CLONE" || exit 2
git log -1 --oneline >> "$OUT"
"$HOME/.local/bin/uv" pip install -q --python "$HOME/.venvs/alankar" --no-deps -e . >> "$OUT" 2>&1
# (no --basetemp: the default, test-output in the clone, is inside the project, as a test asks, and on ext4, as
# ~/.alankar is, so LibTorch gets hard links; never WSL's /tmp, a RAM disk)
timeout 7200 "$HOME/.venvs/alankar/bin/python" -m pytest tests -q -p no:cacheprovider -rs "$@" < /dev/null >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"
# point the venv back at the Windows checkout, as it was
"$HOME/.local/bin/uv" pip install -q --python "$HOME/.venvs/alankar" --no-deps -e /mnt/c/dev/alankar >> "$OUT" 2>&1

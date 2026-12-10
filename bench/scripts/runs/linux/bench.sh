#!/bin/bash
# alankar bench, on Linux, in the Linux-native clone (its programs and files on Linux's own disk).
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/linux_bench.txt
CLONE="$HOME/alankar-clone"
cd "$CLONE" || exit 2
git -C "$CLONE" pull -q /mnt/c/dev/alankar master > "$OUT" 2>&1
git -C "$CLONE" log -1 --oneline >> "$OUT"
"$HOME/.local/bin/uv" pip install -q --python "$HOME/.venvs/alankar" --no-deps -e . >> "$OUT" 2>&1
"$HOME/.venvs/alankar/bin/alankar" bench "$@" >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"
cp "$CLONE/bench/RESULTS_LINUX.md" /mnt/c/dev/alankar/bench/scripts/runs/linux/ 2>/dev/null
"$HOME/.local/bin/uv" pip install -q --python "$HOME/.venvs/alankar" --no-deps -e /mnt/c/dev/alankar >> "$OUT" 2>&1

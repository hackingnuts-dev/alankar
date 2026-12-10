#!/bin/bash
# Some tests on the Windows working copy, from the dev Ubuntu (own basetemp: another run may be going)
cd /mnt/c/dev/alankar || exit 1
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/some_tests.txt
echo "$(git log -1 --oneline) (+ uncommitted changes: $(git status --short | grep -v "^??" | wc -l) files)" > "$OUT"
mkdir -p "$HOME/bt-some"
timeout 3600 "$HOME/.venvs/alankar/bin/python" -m pytest "$@" -q -p no:cacheprovider -rs --basetemp="$HOME/bt-some/run" < /dev/null >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"

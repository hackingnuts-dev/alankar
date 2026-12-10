#!/bin/bash
# As 'tester' in a clean distribution (argument: its name), after user_checks.sh unpacked everything into ~/work:
# the full suite with the release's Python and the test tools beside it, into build/clean-linux/NAME_suite.txt.
set -u
NAME="$1"
W="$HOME/work"
OUT="/mnt/c/dev/alankar/build/clean-linux/${NAME}_suite.txt"
echo "user: $(id -un); systemd --user: $(systemctl --user is-system-running 2>&1); system python3: $(command -v python3)"
cd "$W" || exit 2
timeout 10800 ./alankar/python/bin/python3 -I /mnt/c/dev/alankar/bench/scripts/runs/release_suite.py \
    "$W/alankar" "$W/linux-test-tools" "$W/source" "$W/source/test-output/full" < /dev/null > "$OUT" 2>&1
echo "exit $?" >> "$OUT"
tail -3 "$OUT"

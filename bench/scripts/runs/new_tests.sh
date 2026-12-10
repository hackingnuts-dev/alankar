#!/bin/bash
# Today's new tests, with proof: the commit and time first, then pytest's counts. $1: windows or linux.
set -u
NEW="tests/test_signatures.py tests/test_secrets_check.py tests/test_concept_catalogue.py tests/test_bundle.py
     tests/test_pillars_on_demand.py tests/test_vscode_extension.py tests/test_windows_prebuilt.py"
if [ "$1" = windows ]; then
    cd /c/dev/alankar || exit 2
    PY=.venv/Scripts/python; BT=C:/dev/alankar/bench/scripts/runs/bt_new
    OUT=C:/dev/alankar/bench/scripts/runs/new_tests_windows.txt
else
    cd /mnt/c/dev/alankar || exit 2
    PY="$HOME/.venvs/alankar/bin/python"; BT="$HOME/bt-new"
    OUT=/mnt/c/dev/alankar/bench/scripts/runs/new_tests_linux.txt
fi
{
    echo "commit $(git rev-parse --short HEAD) ($(git status --porcelain --untracked-files=no | wc -l) changed files)"
    echo "started $(date '+%Y-%m-%d %H:%M:%S')"
    timeout 900 $PY -m pytest $NEW -q -p no:cacheprovider --basetemp="$BT" 2>&1 | tail -4
    echo "finished $(date '+%Y-%m-%d %H:%M:%S')"
} > "$OUT" < /dev/null
cat "$OUT"

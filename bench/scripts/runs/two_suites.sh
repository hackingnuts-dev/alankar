#!/bin/bash
# Both full suites on the committed work, one after the other (never at the same time): Windows (the .venv, in the
# checkout), then Linux (a native clone of the same commit on the dev Ubuntu).
cd /c/dev/alankar || exit 2
O=bench/scripts/out/full-windows.txt
S=/c/dev/alankar/bench/scripts/runs
{ git log -1 --oneline; echo "at the start, changed tracked files: $(git status --short --untracked-files=no | wc -l)"; } > $O
rm -rf test-output/full-windows
timeout 14400 .venv/Scripts/python -m pytest tests -q -p no:cacheprovider -rs --basetemp=test-output/full-windows < /dev/null >> $O 2>&1
echo "exit $?" >> $O
{ echo "at the end: $(git log -1 --oneline); changed tracked files: $(git status --short --untracked-files=no | wc -l)"; } >> $O
MSYS_NO_PATHCONV=1 timeout 9000 wsl.exe -d Ubuntu --exec bash /mnt/c/dev/alankar/bench/scripts/runs/linux/clone_suite.sh < /dev/null
echo "windows: $(tail -4 $O | head -1)"
echo "linux: $(tail -2 $S/linux/clone_suite.txt | head -1)"

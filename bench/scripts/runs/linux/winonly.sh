#!/bin/bash
cd ~/alankar-clone || exit 2
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/winonly.txt
: > $OUT
for i in 1 2; do timeout 900 ~/.venvs/alankar/bin/python -m pytest tests/test_windows.py tests/test_automation.py -q -p no:cacheprovider -x --basetemp=$HOME/alk-tmp-win < /dev/null 2>&1 | grep -E "passed|failed|^E  " | head -8 >> $OUT; done

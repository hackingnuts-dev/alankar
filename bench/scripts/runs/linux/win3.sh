#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
for i in 1 2 3; do rm -rf ~/alk-tmp-win; timeout 900 ~/.venvs/alankar/bin/python -m pytest tests/test_windows.py tests/test_automation.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-win < /dev/null 2>&1 | grep -E "passed|failed|^E  |^FAILED" | head -8; done

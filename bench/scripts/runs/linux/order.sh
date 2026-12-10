#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
rm -rf ~/alk-tmp-order; timeout 1200 ~/.venvs/alankar/bin/python -m pytest tests/test_linux.py tests/test_vision.py tests/test_automation.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-order -rfE < /dev/null 2>&1 | grep -E "passed|failed|^E  |^FAILED" | head -12

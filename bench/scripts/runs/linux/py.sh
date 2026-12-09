#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
rm -rf ~/alk-tmp-py; timeout 900 ~/.venvs/alankar/bin/python -m pytest tests/test_python_bridge.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-py -rfE < /dev/null 2>&1 | grep -E "passed|failed|^E  " | head -8

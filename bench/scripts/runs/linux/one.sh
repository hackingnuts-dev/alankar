#!/bin/bash
cd ~/alankar-clone
for i in 1 2 3; do timeout 300 ~/.venvs/alankar/bin/python -m pytest "tests/test_windows.py::$1" -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-one < /dev/null 2>&1 | grep -E "passed|failed|^E  " | head -4; done

#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
for i in 1 2 3 4 5; do
rm -rf ~/alk-tmp-form; timeout 600 ~/.venvs/alankar/bin/python -m pytest tests/test_automation.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-form -k "form_is_read" < /dev/null 2>&1 | tail -1
done

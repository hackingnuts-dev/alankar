#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
rm -rf ~/alk-tmp-form; timeout 1200 ~/.venvs/alankar/bin/python -m pytest tests/test_automation.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-form < /dev/null 2>&1 | tail -2
N=$(nproc); pids=""
for i in $(seq $N); do timeout 300 sh -c 'while :; do :; done' & pids="$pids $!"; done
for i in 1 2 3 4 5; do
rm -rf ~/alk-tmp-form; timeout 600 ~/.venvs/alankar/bin/python -m pytest tests/test_automation.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-form -k "form_is_read" < /dev/null 2>&1 | tail -1
done
kill $pids 2>/dev/null
echo "under load of $N busy loops"

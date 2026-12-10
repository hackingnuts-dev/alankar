#!/bin/bash
cd /mnt/c/dev/alankar || exit 2
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux
timeout 1800 ~/.venvs/alankar/bin/python -m alankar install ai --yes < /dev/null > $OUT/ai-install.txt 2>&1; echo "install exit $?" >> $OUT/ai-install.txt
rm -rf ~/alk-tmp-ai
timeout 2400 ~/.venvs/alankar/bin/python -m pytest tests/test_ai.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-ai -rfEs < /dev/null > $OUT/ai-tests.txt 2>&1; echo "exit $?" >> $OUT/ai-tests.txt

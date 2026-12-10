#!/bin/bash
cd /mnt/c/dev/alankar || exit 2
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux
rm -rf ~/alk-tmp-speech
timeout 3000 ~/.venvs/alankar/bin/python -m pytest tests/test_speech.py tests/test_signals.py tests/test_signals_identify.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-speech -rfEs < /dev/null > $OUT/speech-tests.txt 2>&1; echo "exit $?" >> $OUT/speech-tests.txt

#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
for i in 1 2 3; do rm -rf ~/alk-tmp-play; timeout 300 ~/.venvs/alankar/bin/python -m pytest tests/test_speech.py -k "sound_server or microphone_on_linux" -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-play < /dev/null 2>&1 | grep -E "passed|failed|^E  " | head -4; done

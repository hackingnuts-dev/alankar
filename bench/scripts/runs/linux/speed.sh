#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
for dev in card processor; do
  if [ $dev = processor ]; then export ALANKAR_AI_DEVICE=processor; fi
  rm -rf ~/alk-tmp-sp; timeout 1200 ~/.venvs/alankar/bin/python -m pytest tests/test_ai.py -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-sp -k handwritten --durations=1 < /dev/null 2>&1 | grep -E "call|passed|failed"
done

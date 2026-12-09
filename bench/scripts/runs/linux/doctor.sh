#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
timeout 600 ~/.venvs/alankar/bin/python -m alankar doctor < /dev/null 2>&1 | grep -i -A1 "libtorch\|digits" | head -8

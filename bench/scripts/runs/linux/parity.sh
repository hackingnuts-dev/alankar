#!/bin/bash
source ~/.venvs/alankar/bin/activate
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
cd "$(mktemp -d)" && python -m alankar parity 2>&1 | tail -6

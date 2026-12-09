#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
timeout 1800 ~/.venvs/alankar/bin/python -m alankar install ai --yes < /dev/null 2>&1 | tr '\r' '\n' | grep -v "%)$" | tail -40
du -sh ~/.alankar/libtorch/* 2>/dev/null
ls ~/.alankar/libtorch/2.12.1-cu132/licences/ 2>/dev/null | head -20

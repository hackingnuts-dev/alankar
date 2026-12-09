#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
L=~/.alankar/libtorch/2.12.1-cu132
echo "whole folder: $(du -sb $L | cut -f1)"
rm -rf ~/alk-tmp-ai; timeout 3000 ~/.venvs/alankar/bin/python -m pytest $(ls tests/test_ai*.py tests/test_torch*.py 2>/dev/null) -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-ai -rfE -x < /dev/null 2>&1 | tail -25

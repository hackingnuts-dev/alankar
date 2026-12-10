#!/bin/bash
# The whole test suite, on Linux, from the Windows checkout (the pyc files and temporary folders stay in Linux's home).
cd /mnt/c/dev/alankar || exit 2
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
rm -rf "${HOME:?}/alk-tmp"
"$HOME/.venvs/alankar/bin/python" -m pytest tests -q -p no:cacheprovider --basetemp="$HOME/alk-tmp" -rs "$@" \
    > /mnt/c/dev/alankar/bench/scripts/runs/linux/linux_suite.txt 2>&1
echo "exit $?" >> /mnt/c/dev/alankar/bench/scripts/runs/linux/linux_suite.txt

#!/bin/bash
cd /mnt/c/dev/alankar || exit 1
timeout 1800 "$HOME/.venvs/alankar/bin/python" /mnt/c/dev/alankar/bench/scripts/runs/linux/make_table.py < /dev/null
echo "exit $?"

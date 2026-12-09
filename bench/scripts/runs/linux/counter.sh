#!/bin/bash
cd ~/alankar-clone && timeout 120 ~/.venvs/alankar/bin/python /mnt/c/dev/alankar/bench/scripts/runs/linux/counter.py < /dev/null 2>&1 | tail -8

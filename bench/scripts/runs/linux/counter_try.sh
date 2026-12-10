#!/bin/bash
source ~/.venvs/alankar/bin/activate; cd /mnt/c/dev/alankar
python /mnt/c/dev/alankar/bench/scripts/runs/linux/counter_try.py 2>&1 | grep -v "MESA\|dbind\|^$" | tail

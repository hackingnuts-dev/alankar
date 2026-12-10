#!/bin/bash
source ~/.venvs/alankar/bin/activate; cd /mnt/c/dev/alankar
python -m alankar build examples/calculator.alk -o ~/gtktest/calc | tail -1
/usr/bin/python3 /mnt/c/dev/alankar/bench/scripts/runs/linux/x11_try.py 2>&1 | grep -v Deprec | tail

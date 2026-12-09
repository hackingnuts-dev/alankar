#!/bin/bash
source ~/.venvs/alankar/bin/activate; cd /mnt/c/dev/alankar
python -m alankar build examples/calculator.alk -o ~/gtktest/calc | tail -2
/usr/bin/python3 /mnt/c/dev/alankar/bench/scripts/runs/linux/atspi_probe2.py 2>&1 | tail -60

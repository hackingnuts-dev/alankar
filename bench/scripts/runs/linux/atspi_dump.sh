#!/bin/bash
mkdir -p ~/gtktest
bash /mnt/c/dev/alankar/bench/scripts/runs/linux/gtkbuild.sh | head -2
/usr/bin/python3 /mnt/c/dev/alankar/bench/scripts/runs/linux/atspi_dump.py 2>&1 | tail -40

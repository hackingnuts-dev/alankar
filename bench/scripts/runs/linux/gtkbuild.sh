#!/bin/bash
source ~/.venvs/alankar/bin/activate
cd /mnt/c/dev/alankar
S=/mnt/c/dev/alankar/bench/scripts/runs/gtk
python -m alankar build /mnt/c/dev/alankar/examples/point_of_sale.alk -o $HOME/gtktest/hello 2>&1 | tail -20
ls -la $HOME/gtktest/hello && ldd $HOME/gtktest/hello | head -4

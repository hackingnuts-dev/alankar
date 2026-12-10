#!/bin/bash
for f in a b c d e f g; do printf "%s: " $f; /mnt/c/dev/alankar/bench/scripts/runs/linux/mini/$f; echo " [exit $?]"; done

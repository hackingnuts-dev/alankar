#!/bin/bash
rm -rf ~/cuda-peek && mkdir -p ~/cuda-peek
timeout 300 ~/.venvs/alankar/bin/python -I /mnt/c/dev/alankar/bench/scripts/runs/peek2.py ~/cuda-peek /mnt/c/dev/alankar/bench/scripts/runs/nvidia-licences < /dev/null
cd ~/cuda-peek
for f in *.so*; do echo "$f: $(readelf -d $f | grep -E 'RUNPATH|RPATH' | sed 's/.*\[//')  needs: $(readelf -d $f | grep NEEDED | sed 's/.*\[//;s/\]//' | tr '\n' ' ')"; done

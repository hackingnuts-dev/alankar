#!/bin/bash
timeout 300 ~/.venvs/alankar/bin/python -I /mnt/c/dev/alankar/bench/scripts/runs/inspect_cuda.py < /dev/null
mkdir -p ~/cuda-peek && cd ~/cuda-peek && rm -rf libtorch && timeout 300 unzip -q ~/.alankar/cache/libtorch-shared-with-deps-2.12.1+cu132.zip 'libtorch/lib/*' < /dev/null
for f in libtorch/lib/*.so*; do echo "$f: $(readelf -d $f | grep -E 'RUNPATH|RPATH' | sed 's/.*\[//')  needs: $(readelf -d $f | grep NEEDED | sed 's/.*\[//;s/\]//' | tr '\n' ' ')"; done

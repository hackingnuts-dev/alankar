#!/bin/bash
set -e
source ~/.venvs/alankar/bin/activate
cd /mnt/c/dev/alankar
CACHE=$(python -c "from alankar.tools.install import cache_folder; print(cache_folder())")
mkdir -p "$CACHE"
cp /mnt/c/dev/alankar/bench/scripts/runs/mbedtls-src/mbedtls-3.6.8.tar.bz2 "$CACHE/"
time python -m alankar install internet --yes
ls -la ~/.alankar/mbedtls/3.6.8-linux/lib

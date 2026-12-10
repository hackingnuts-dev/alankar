#!/bin/bash
cd /mnt/c/dev/alankar/bench || exit 2
PY="$HOME/.venvs/alankar/bin/python"
OUT="$HOME/zigflags"; mkdir -p "$OUT"
for flags in "-target x86_64-linux-musl -static -march=native" "-target x86_64-linux-musl -static -mcpu=native" "-march=native"; do
    echo "== $flags"
    $PY -m ziglang c++ -O3 -std=c++17 $flags -o "$OUT/primes" find_primes.cpp 2>&1 | tail -3
    file "$OUT/primes" 2>/dev/null | cut -c1-150
    "$OUT/primes" | head -2
    rm -f "${OUT:?}/primes"
done

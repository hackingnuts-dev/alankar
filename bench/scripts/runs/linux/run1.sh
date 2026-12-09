#!/bin/bash
f=/mnt/c/dev/alankar/bench/scripts/runs/linux/hello
head -c 20 "$f" | od -An -c | head -1
"$f"; echo "exit $?"

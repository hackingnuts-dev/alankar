#!/bin/bash
cd ~/gtktest && rm -f plain.txt plain.txt.locked
GSK_RENDERER=cairo timeout 6 ./mix < /dev/null 2>/dev/null
echo "exit $? (124 = still showing its window when stopped)"
ls -la plain.txt.locked && head -c 8 plain.txt.locked | od -c | head -1

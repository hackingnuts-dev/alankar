#!/bin/bash
cd /mnt/c/dev/alankar/alankar/bridges/linux
timeout 300 ~/.venvs/alankar/bin/python -m ziglang cc -target x86_64-linux-musl -std=c11 -O2 -Wall -Wextra -fno-sanitize=all -DALANKAR_VERSION='"0.1.0"' -c windows_api.c -o ~/wapi-test.o < /dev/null 2>&1 | tail -15; echo "rc ${PIPESTATUS[0]}"
df -h ~ | tail -1; du -sh ~/.cache/zig 2>/dev/null

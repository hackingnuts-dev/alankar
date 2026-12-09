#!/bin/bash
cd "$HOME/alankar-clone/bench/build/tasks" || exit 2
which strace ltrace perf 2>/dev/null
ls -la read_write_files_alk
time ./read_write_files_alk
if command -v strace > /dev/null; then strace -c -f ./read_write_files_alk 2>&1 | head -25; fi

#!/bin/bash
# From Windows (Git Bash): on each clean distribution in turn, the checks (system python3 hidden), then the full
# suite as the normal user 'tester'.
S=/mnt/c/dev/alankar/bench/scripts/runs/linux
export MSYS_NO_PATHCONV=1
for d in alankar-min alankar-desk; do
    echo "=== $d"
    wsl.exe -d "$d" -u root --exec bash "$S/python_hide.sh" hide < /dev/null
    timeout 3600 wsl.exe -d "$d" -u tester --exec bash "$S/user_checks.sh" "$d" < /dev/null
    echo "checks exit $?"
    wsl.exe -d "$d" -u root --exec bash "$S/python_hide.sh" show < /dev/null
    timeout 11000 wsl.exe -d "$d" -u tester --exec bash "$S/user_suite.sh" "$d" < /dev/null
    echo "suite exit $?"
done

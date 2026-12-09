#!/bin/bash
cd /mnt/c/dev/alankar/bench/scripts/runs/linux
./ret; echo "exit $?"
./ex; echo "exit $?"
./stop >/dev/null 2>&1; echo "stop exit $?"
./deep >/dev/null 2>&1; echo "deep exit $?"

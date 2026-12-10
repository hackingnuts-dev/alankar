#!/bin/bash
source ~/.venvs/alankar/bin/activate; cd /mnt/c/dev/alankar
timeout 600 python -m alankar build /mnt/c/dev/alankar/bench/scripts/runs/gtk/mix.alk -o ~/gtktest/mix < /dev/null 2>&1 | tail -5
ldd ~/gtktest/mix | grep -E "gtk-4|libc.so"; ls ~/.alankar/mbedtls ~/.alankar/libsodium

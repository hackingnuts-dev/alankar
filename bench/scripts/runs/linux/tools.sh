#!/bin/bash
for t in clang gcc cc git pip3 make ld python3 sudo apt; do
  printf '%-8s ' "$t"; command -v "$t" || echo "(missing)"
done
python3 -m pip --version 2>&1 | head -1
python3 -c "import ensurepip; print('ensurepip ok')" 2>&1 | tail -1
id -un; sudo -n true 2>&1 && echo "sudo without password: yes" || echo "sudo without password: no"

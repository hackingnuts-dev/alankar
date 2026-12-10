#!/bin/bash
cd ~/alankar-src 2>/dev/null || cd /mnt/c/dev/alankar
cd /mnt/c/dev/alankar
export PYTHONDONTWRITEBYTECODE=1
timeout 600 ~/.venvs/alankar/bin/python -I -c "import sys; sys.path.insert(0, '.'); sys.argv=['x', *sys.argv[1:]]; exec(open('$1').read())" ask_my_name_age point_of_sale < /dev/null 2>&1

#!/bin/bash
cd ~/incl-try
H="/usr/include/c++/15 /usr/include/x86_64-linux-gnu/c++/15 /usr/include/c++/15/backward"
timeout 120 $HOME/.venvs/alankar/bin/python -m ziglang c++ -target x86_64-linux-gnu.2.43 -nostdinc++ $(for h in $H; do echo -I$h; done) --system-header-prefix=c++/ -Wall -c t.cpp -o t.o < /dev/null 2>&1 | tail -3; echo "rc ${PIPESTATUS[0]}"

#!/bin/bash
cd ~/incl-try
ZL=$HOME/.venvs/alankar/lib/python3.14/site-packages/ziglang/lib
H="/usr/include/c++/15 /usr/include/x86_64-linux-gnu/c++/15 /usr/include/c++/15/backward"
D="$ZL/include $ZL/libc/include/x86-linux-gnu $ZL/libc/include/generic-glibc $ZL/libc/include/x86-linux-any $ZL/libc/include/any-linux-any"
for opt in -nostdinc -nostdlibinc; do
echo "== $opt"; timeout 120 $HOME/.venvs/alankar/bin/python -m ziglang c++ -target x86_64-linux-gnu.2.43 -nostdinc++ $opt $(for h in $H $D; do echo -isystem $h; done) -c t.cpp -o t.o < /dev/null 2>&1 | tail -2; echo "rc ${PIPESTATUS[0]}"
done
timeout 60 $HOME/.venvs/alankar/bin/python -m ziglang c++ -target x86_64-linux-gnu.2.43 -nostdinc++ -nostdinc $(for h in $H $D; do echo -isystem $h; done) -E -v -x c++ /dev/null < /dev/null 2>&1 | sed -n '/search starts here/,/End of search/p'

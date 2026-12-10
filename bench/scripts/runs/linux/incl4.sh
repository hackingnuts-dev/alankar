#!/bin/bash
cd ~/incl-try
printf '#include <cmath>\n#include <string>\nfloat f(float a){ return std::fmod(a, 2.0f) + std::string("x").size(); }\n' > t2.cpp
H="/usr/include/c++/15 /usr/include/x86_64-linux-gnu/c++/15 /usr/include/c++/15/backward"
for extra in "" "--system-header-prefix=" "-Wno-invalid-constexpr"; do
echo "== [$extra]"; timeout 120 $HOME/.venvs/alankar/bin/python -m ziglang c++ -target x86_64-linux-gnu.2.43 -std=c++17 -nostdinc++ $(for h in $H; do echo -I$h; done) $extra -Wall -c t2.cpp -o t2.o < /dev/null 2>&1 | grep -E "error|warnings? generated" | tail -2; echo "rc ${PIPESTATUS[0]}"
done

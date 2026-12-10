#!/bin/bash
cd ~ && mkdir -p incl-try && cd incl-try
printf '#include <string>\n#include <vector>\nint f(){ std::string s="x"; std::vector<int> v{1}; return (int)s.size()+v[0]; }\n' > t.cpp
Z="timeout 120 $HOME/.venvs/alankar/bin/python -m ziglang c++ -target x86_64-linux-gnu.2.43 -nostdinc++ -c t.cpp -o t.o"
H="/usr/include/c++/15 /usr/include/x86_64-linux-gnu/c++/15 /usr/include/c++/15/backward"
echo "== isystem"; $Z $(for h in $H; do echo -isystem $h; done) < /dev/null 2>&1 | tail -1; echo "rc ${PIPESTATUS[0]}"
echo "== cxx-isystem"; $Z $(for h in $H; do echo -cxx-isystem $h; done) < /dev/null 2>&1 | tail -2; echo "rc ${PIPESTATUS[0]}"
echo "== zig dirs"; timeout 60 $HOME/.venvs/alankar/bin/python -m ziglang c++ -target x86_64-linux-gnu.2.43 -nostdinc++ -E -v -x c++ /dev/null < /dev/null 2>&1 | sed -n '/search starts here/,/End of search/p'

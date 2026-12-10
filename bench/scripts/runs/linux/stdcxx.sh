#!/bin/bash
timeout 60 apt-get install -s --no-install-recommends libstdc++-15-dev < /dev/null 2>&1 | grep -E "^Inst|newly"
for p in libstdc++-15-dev libgcc-15-dev; do timeout 30 apt-cache show $p < /dev/null 2>/dev/null | grep -E "^(Package|Version|Installed-Size|Size):" | head -4; done
ls /usr/share/doc/libstdc++6/copyright 2>/dev/null && grep -m3 -i "GCC RUNTIME LIBRARY EXCEPTION\|GPL" /usr/share/doc/libstdc++6/copyright

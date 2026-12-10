#!/bin/bash
for p in gcc-15-base libasan8 libitm1 liblsan0 libtsan2 libubsan1 libhwasan0 libquadmath0 libgcc-15-dev libstdc++-15-dev; do timeout 30 apt-cache show $p < /dev/null 2>/dev/null | awk -v p=$p '/^Size:/{s=$2} /^Installed-Size:/{i=$2} /^$/{if(s){print p, s, i; exit}}'; done

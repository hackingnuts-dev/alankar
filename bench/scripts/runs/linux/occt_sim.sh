#!/bin/bash
pkgs=$(apt-get -s install --no-install-recommends libocct-modeling-algorithms-dev libocct-data-exchange-dev libocct-modeling-data-dev libocct-foundation-dev libocct-visualization-dev 2>/dev/null | awk '/^Inst /{print $2}')
n=$(echo "$pkgs" | grep -c .); dl=0; inst=0
for p in $pkgs; do s=$(apt-cache show --no-all-versions "$p" | awk '/^Size:/{print $2; exit}'); i=$(apt-cache show --no-all-versions "$p" | awk '/^Installed-Size:/{print $2; exit}'); dl=$((dl+${s:-0})); inst=$((inst+${i:-0})); done
printf "OCCT: %d packages, download %.1f MB, installed %.1f MB\n" "$n" "$(echo "$dl/1048576"|bc -l)" "$(echo "$inst/1024"|bc -l)"
echo $pkgs | tr ' ' '\n' | head -40 | tr '\n' ' '

#!/bin/bash
# What 'apt install' would add for each group, without installing anything (a simulation needs no sudo).
for group in "libgtk-4-dev" "libpipewire-0.3-dev libasound2-dev" "libcups2-dev" "libdbus-1-dev" "libatspi2.0-dev" "libpq-dev" "libcairo2-dev" "libfontconfig-dev libfreetype-dev" "libicu-dev" "libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libgl-dev libwayland-dev libxkbcommon-dev" "libavcodec-dev libavformat-dev libavutil-dev libswscale-dev libswresample-dev" "libpython3-dev" "libocct-modeling-algorithms-dev libocct-data-exchange-dev libocct-visualization-dev"; do
  pkgs=$(apt-get -s install --no-install-recommends $group 2>/dev/null | awk '/^Inst /{print $2}')
  n=$(echo "$pkgs" | grep -c .)
  dl=0; inst=0
  for p in $pkgs; do
    s=$(apt-cache show --no-all-versions "$p" 2>/dev/null | awk '/^Size:/{print $2; exit}')
    i=$(apt-cache show --no-all-versions "$p" 2>/dev/null | awk '/^Installed-Size:/{print $2; exit}')
    dl=$((dl + ${s:-0})); inst=$((inst + ${i:-0}))
  done
  printf "%-60s %3d packages  download %6.1f MB  installed %7.1f MB\n" "$group" "$n" "$(echo "$dl/1048576" | bc -l)" "$(echo "$inst/1024" | bc -l)"
done
apt-cache policy libgtk-4-dev libpq-dev libpipewire-0.3-dev libavcodec-dev | grep -E "^[a-z]|Candidate"

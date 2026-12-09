#!/bin/bash
apt-cache policy libavcodec-dev libocct-modeling-algorithms-dev 2>&1 | head -8
grep -h "^Components\|^Types\|^Suites" /etc/apt/sources.list.d/*.sources 2>/dev/null | sort | uniq -c
ALL="libgtk-4-dev libpipewire-0.3-dev libasound2-dev libcups2-dev libdbus-1-dev libatspi2.0-dev libpq-dev libcairo2-dev libfontconfig-dev libfreetype-dev libicu-dev libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libgl-dev libwayland-dev libxkbcommon-dev libpython3-dev"
pkgs=$(apt-get -s install --no-install-recommends $ALL 2>/dev/null | awk '/^Inst /{print $2}')
n=$(echo "$pkgs" | grep -c .); dl=0; inst=0
for p in $pkgs; do
  s=$(apt-cache show --no-all-versions "$p" | awk '/^Size:/{print $2; exit}'); i=$(apt-cache show --no-all-versions "$p" | awk '/^Installed-Size:/{print $2; exit}')
  dl=$((dl + ${s:-0})); inst=$((inst + ${i:-0}))
done
printf "ALL: %d packages, download %.1f MB, installed %.1f MB\n" "$n" "$(echo "$dl/1048576" | bc -l)" "$(echo "$inst/1024" | bc -l)"
df -h / | tail -1

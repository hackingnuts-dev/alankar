#!/bin/bash
size() {
  pkgs=$(apt-get -s install --no-install-recommends "$@" 2>/dev/null | awk '/^Inst /{print $2}')
  n=$(echo "$pkgs" | grep -c .); dl=0; inst=0
  for p in $pkgs; do s=$(apt-cache show --no-all-versions "$p" | awk '/^Size:/{print $2; exit}'); i=$(apt-cache show --no-all-versions "$p" | awk '/^Installed-Size:/{print $2; exit}'); dl=$((dl+${s:-0})); inst=$((inst+${i:-0})); done
  printf "%-45s %3d pkgs  dl %6.1f MB  inst %6.1f MB   %s\n" "$*" "$n" "$(echo "$dl/1048576"|bc -l)" "$(echo "$inst/1024"|bc -l)" "$(echo $pkgs | tr '\n' ' ' | cut -c1-150)"
}
size libpulse-dev
size pulseaudio-utils
size libspeechd-dev
size speech-dispatcher espeak-ng
size espeak-ng libespeak-ng-dev
size postgresql
size libsystemd-dev
size libnotify-dev
size libpulse-dev libspeechd-dev speech-dispatcher espeak-ng pulseaudio-utils postgresql
for p in libpulse-dev libspeechd-dev speech-dispatcher espeak-ng postgresql pulseaudio-utils; do echo "$p: $(apt-cache show --no-all-versions $p | grep -m1 -i '^Version')"; done

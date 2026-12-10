#!/bin/bash
# The demos runner with the Windows release's own launcher (the unpacked package from win_check_package.sh), in a
# fresh work folder. Output: build/release-0.1/demos.txt
cd /c/dev/alankar || exit 2
A="$(cygpath -wa build/release-0.1/package-check/alankar/alankar.cmd)"
OUT=build/release-0.1/demos.txt
WORK="$(cygpath -wa build/release-0.1/demos-work)"
rm -rf build/release-0.1/demos-work
{ git log -1 --oneline; echo "launcher: $A"; powershell -NoProfile -Command \
  "(Get-CimInstance Win32_Battery).BatteryStatus" | sed 's/^/battery status (2 = on mains): /'; } > "$OUT"
timeout 3600 cmd //c "$A" demos --out "$WORK" < /dev/null >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"

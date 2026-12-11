#!/bin/bash
# The demos runner with the Windows release's own launcher (the unpacked package from win_check_package.sh), in a
# fresh work folder. Output: $R/demos.txt (R: ALANKAR_RELEASE_DIR, default build/release-0.1)
cd /c/dev/alankar || exit 2
R=${ALANKAR_RELEASE_DIR:-build/release-0.1}
A="$(cygpath -wa "$R/package-check/alankar/alankar.cmd")"
OUT=$R/demos.txt
rm -rf "${R:?}/demos-work"
WORK="$(cygpath -wa "$R/demos-work")"
{ git log -1 --oneline; echo "launcher: $A"; powershell -NoProfile -Command \
  "(Get-CimInstance Win32_Battery).BatteryStatus" | sed 's/^/battery status (2 = on mains): /'; } > "$OUT"
timeout 3600 cmd //c "$A" demos --out "$WORK" < /dev/null >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"

#!/bin/bash
# The 3% check before a release (release_vs_master.py), on this PC, on mains power.
# Output: $R/vs-master-RUNS.txt (R: ALANKAR_RELEASE_DIR, default build/release-0.1; the Windows release built in
# $R/windows).  Usage: release_vs_master.sh [RUNS] [TASK ...]
cd /c/dev/alankar || exit 2
RUNS="${1:-10}"; shift
R=${ALANKAR_RELEASE_DIR:-build/release-0.1}
MASTER=build/master-worktree
[ -d "$MASTER" ] || git worktree add --detach "$MASTER" master || exit 2
OUT="$R/vs-master-$RUNS.txt"
{ echo "release: $(git log -1 --oneline) (the files in $R/windows)"
  echo "master:  $(git -C "$MASTER" log -1 --oneline)"
  echo "host time: $(date '+%F %T %z')"
  powershell -NoProfile -Command "(Get-CimInstance Win32_Battery).BatteryStatus" | sed 's/^/battery status (2 = on mains): /'
} > "$OUT"
# (timings count only on mains power: on battery, Windows slows the processor down)
if ! grep -q "on mains): 2" "$OUT"; then echo "not on mains power: nothing timed" | tee -a "$OUT"; exit 3; fi
timeout 5400 .venv/Scripts/python bench/scripts/runs/release_vs_master.py "$MASTER" "$R/windows" \
    "$R/vs-master-work-$RUNS" "$RUNS" "$@" < /dev/null >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"

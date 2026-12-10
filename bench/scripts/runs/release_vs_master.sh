#!/bin/bash
# The 3% check before a release (release_vs_master.py), on this PC, on mains power.
# Output: build/release-0.1/vs-master-RUNS.txt.  Usage: release_vs_master.sh [RUNS] [TASK ...]
cd /c/dev/alankar || exit 2
RUNS="${1:-10}"; shift
MASTER=build/master-worktree
[ -d "$MASTER" ] || git worktree add --detach "$MASTER" master || exit 2
OUT="build/release-0.1/vs-master-$RUNS.txt"
{ echo "release: $(git log -1 --oneline) (files built from d630eca)"
  echo "master:  $(git -C "$MASTER" log -1 --oneline)"
  echo "host time: $(date '+%F %T %z')"
  powershell -NoProfile -Command "(Get-CimInstance Win32_Battery).BatteryStatus" | sed 's/^/battery status (2 = on mains): /'
} > "$OUT"
# (timings count only on mains power: on battery, Windows slows the processor down)
if ! grep -q "on mains): 2" "$OUT"; then echo "not on mains power: nothing timed" | tee -a "$OUT"; exit 3; fi
timeout 5400 .venv/Scripts/python bench/scripts/runs/release_vs_master.py "$MASTER" build/release-0.1/windows \
    "build/release-0.1/vs-master-work-$RUNS" "$RUNS" "$@" < /dev/null >> "$OUT" 2>&1
echo "exit $?" >> "$OUT"

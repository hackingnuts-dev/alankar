#!/bin/bash
# Run one phase of in_vm_test.ps1 inside the clean VM as its local user, through VirtualBox's guest control.
# Output: build/clean-machine/test-PHASE.txt, starting with the commit and the time.
# Usage: run_in_vm.sh PHASE   (facts, install or uninstall)
set -u
export MSYS_NO_PATHCONV=1   # (Windows-style arguments pass to VBoxManage unchanged)
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
cd /c/dev/alankar || exit 2
PHASE="$1"; OUT="build/clean-machine/test-$PHASE.txt"
PASSWORD="$(cygpath -wa build/clean-machine/tester-password.txt)"
SCRIPT='C:\Users\tester\in_vm_test.ps1'
RELEASE=build/release-0.1/dist/alankar-0.1.0-windows-x64.exe
EXPECTED=$(sha256sum "$RELEASE" | cut -d' ' -f1)
{ echo "$(git log -1 --oneline) (the commit the tests and the release are at)"; echo "host time: $(date '+%F %T %z')"
  echo "the release's installer: $EXPECTED"
  cmp -s "$RELEASE" build/clean-machine/share/alankar-0.1.0-windows-x64.exe && echo "the share holds that same file" \
      || echo "THE SHARE HOLDS A DIFFERENT FILE"; } > "$OUT"
"$V" guestcontrol alankar-clean-win11 copyto --username tester --passwordfile "$PASSWORD" \
    "$(cygpath -wa bench/scripts/runs/clean/in_vm_test.ps1)" "$SCRIPT" >> "$OUT" 2>&1 || exit 2
timeout 7200 "$V" guestcontrol alankar-clean-win11 run --username tester --passwordfile "$PASSWORD" --timeout 7000000 \
    --exe 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -- -NoProfile -NonInteractive \
    -ExecutionPolicy Bypass -File "$SCRIPT" -Phase "$PHASE" -Expected "$EXPECTED" < /dev/null >> "$OUT" 2>&1
echo "guest control exit $?" >> "$OUT"

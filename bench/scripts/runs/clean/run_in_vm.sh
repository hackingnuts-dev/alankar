#!/bin/bash
# Run one phase of in_vm_test.ps1 inside the clean VM as its local user, through VirtualBox's guest control.
# Output: build/clean-machine/test-PHASE.txt, starting with the commit and the time.
# Usage: run_in_vm.sh PHASE   (facts, install or uninstall)
# ALANKAR_INSTALLER: test another installer than the 0.1.0 release's (the share must hold a copy of it, by the same
# name). The commit shown is that of the checkout this script is in, with its count of uncommitted changes.
set -u
export MSYS_NO_PATHCONV=1   # (Windows-style arguments pass to VBoxManage unchanged)
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
CHECKOUT=$(cd "$(dirname "$0")/../../../.." && pwd -W)   # (a Windows path: with MSYS_NO_PATHCONV, git needs one)
cd /c/dev/alankar || exit 2
PHASE="$1"; OUT="build/clean-machine/test-$PHASE.txt"
PASSWORD="$(cygpath -wa build/clean-machine/tester-password.txt)"
SCRIPT='C:\Users\tester\in_vm_test.ps1'
RELEASE=${ALANKAR_INSTALLER:-build/release-0.1/dist/alankar-0.1.0-windows-x64.exe}
EXPECTED=$(sha256sum "$RELEASE" | cut -d' ' -f1)
NAME=$(basename "$RELEASE")   # (the share holds a copy by the same name)
{ echo "$(git -C "$CHECKOUT" log -1 --oneline) (the commit the tests are at; uncommitted changed files:" \
       "$(git -C "$CHECKOUT" status --short | wc -l))"
  echo "installer tested: $RELEASE"; echo "host time: $(date '+%F %T %z')"
  echo "the release's installer: $EXPECTED"
  cmp -s "$RELEASE" "build/clean-machine/share/$NAME" && echo "the share holds that same file" \
      || echo "THE SHARE HOLDS A DIFFERENT FILE"; } > "$OUT"
"$V" guestcontrol alankar-clean-win11 copyto --username tester --passwordfile "$PASSWORD" \
    "$(cygpath -wa "$CHECKOUT/bench/scripts/runs/clean/in_vm_test.ps1")" "$SCRIPT" >> "$OUT" 2>&1 || exit 2
timeout 7200 "$V" guestcontrol alankar-clean-win11 run --username tester --passwordfile "$PASSWORD" --timeout 7000000 \
    --exe 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -- -NoProfile -NonInteractive \
    -ExecutionPolicy Bypass -File "$SCRIPT" -Phase "$PHASE" -Expected "$EXPECTED" -Installer "$NAME" < /dev/null >> "$OUT" 2>&1
echo "guest control exit $?" >> "$OUT"

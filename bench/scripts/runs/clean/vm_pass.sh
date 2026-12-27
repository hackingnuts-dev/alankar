#!/bin/bash
# One clean-VM pass of a release's installer (0.1.5 on): restore the snapshot, 3D acceleration on, start the VM
# (headless), the install phase (in_vm_test.ps1 through run_in_vm.sh), then the release's driver in the signed-in
# person's session (opened from the Run box, so its windows are on the real screen and get real input), the host
# taking a screenshot whenever the driver asks (WORK\shoot-NAME), the driver's folder copied out, the uninstall
# phase, and the VM switched off. Every wait is at most 10 minutes; on a timeout: a screenshot, and exit 1.
# Output: RESULTS (test-install.txt, the driver's folder, shots\*.png, test-uninstall.txt, vm-pass.log).
# Usage: vm_pass.sh INSTALLER DRIVER RESULTS   e.g. vm_pass.sh build/release-0.1.5/dist/alankar-0.1.5-windows-x64.exe
#            bench/scripts/runs/clean/vm_studio_015.py build/clean-machine/results-0.1.5
set -u
export MSYS_NO_PATHCONV=1
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
N=alankar-clean-win11
cd /c/dev/alankar || exit 2
INSTALLER="$1"; DRIVER="$2"; RESULTS="$3"
PASSWORD="$(cygpath -wa build/clean-machine/tester-password.txt)"
GUEST='C:\Users\tester\vmpass'
NAME=$(basename "$INSTALLER")
mkdir -p "$RESULTS/shots"
LOG="$RESULTS/vm-pass.log"
: > "$LOG"
say() { echo "$*" | tee -a "$LOG"; }
# (the sign-in options right after the subcommand: after a 'run ... --' they would be the guest program's own words,
# and VirtualBox would try with no user at all, as the first two passes of 0.1.5 did)
g() { local sub="$1"; shift; timeout 120 "$V" guestcontrol $N "$sub" --username tester --passwordfile "$PASSWORD" "$@" < /dev/null; }
grun() { g run --timeout 60000 --exe 'C:\Windows\System32\cmd.exe' -- /c "$@"; }
shot() { if timeout 60 "$V" controlvm $N screenshotpng "$(cygpath -wa "$RESULTS/shots/$1.png")" < /dev/null >> "$LOG" 2>&1
         then say "shot $1 at $(date +%T)"; else say "shot $1 FAILED at $(date +%T)"; fi; }
off() { timeout 120 "$V" controlvm $N poweroff < /dev/null >> "$LOG" 2>&1; sleep 5; say "VM off at $(date +%T)"; }
give_up() { shot "timeout-$1"; say "GAVE UP: $1 (screenshot above)"; off; exit 1; }

say "installer: $NAME $(sha256sum "$INSTALLER" | cut -c1-16); driver: $DRIVER; commit $(git log -1 --oneline)"
cmp -s "$INSTALLER" "build/clean-machine/share/$NAME" || { cp "$INSTALLER" build/clean-machine/share/ && say "copied the installer to the share"; }
timeout 300 "$V" snapshot $N restore clean-windows < /dev/null >> "$LOG" 2>&1 || { say "restore failed"; exit 2; }
timeout 60 "$V" modifyvm $N --accelerate-3d on < /dev/null && say "3D acceleration on (for OpenGL; the snapshot itself is unchanged)"
timeout 300 "$V" startvm $N --type headless < /dev/null >> "$LOG" 2>&1 || { say "start failed"; exit 2; }
# (the guest service answers once, then may restart while Windows settles: asked again after 2 more minutes)
bash bench/scripts/runs/clean/wait_guest.sh 10 >> "$LOG" 2>&1 || give_up guest
say "guest ready at $(date +%T)"
sleep 120
bash bench/scripts/runs/clean/wait_guest.sh 10 >> "$LOG" 2>&1 || give_up guest-again
say "guest ready at $(date +%T)"

ALANKAR_INSTALLER="$INSTALLER" timeout 3000 bash bench/scripts/runs/clean/run_in_vm.sh install
say "install phase exit $? at $(date +%T)"
mv build/clean-machine/test-install.txt "$RESULTS/"

# the driver and its launcher, then the Run box (Win+R), in the signed-in session
# (after the installer the guest service may refuse a logon for a while, as it did on 2026-12-26: waited for again,
# and each step tried up to 5 times)
bash bench/scripts/runs/clean/wait_guest.sh 10 >> "$LOG" 2>&1 || give_up guest-after-install
GO="$RESULTS/go-main.cmd"
printf '@echo off\r\nfor /f %%%%v in (%%LOCALAPPDATA%%\\Programs\\Alankar\\current) do set V=%%%%v\r\n"%%LOCALAPPDATA%%\\Programs\\Alankar\\versions\\%%V%%\\python\\python.exe" %s\\driver.py %s > %s\\driver-main.log 2>&1\r\n' \
    "$GUEST" "$GUEST" "$GUEST" > "$GO"
tries() { local i; for i in 1 2 3 4 5; do "$@" >> "$LOG" 2>&1 && return 0; say "  (try $i failed: $1 ${*: -1})"; sleep 20; done; return 1; }
tries g mkdir --parents "$GUEST" || give_up make-folder
tries g copyto "$(cygpath -wa "$DRIVER")" "$GUEST\\driver.py" || give_up copy-driver
tries g copyto "$(cygpath -wa "$GO")" "$GUEST\\go-main.cmd" || give_up copy-go
say "driver copied at $(date +%T)"
shot run-box-before
timeout 30 "$V" controlvm $N keyboardputscancode e0 5b 13 93 e0 db < /dev/null
sleep 3
timeout 30 "$V" controlvm $N keyboardputstring "$GUEST\\go-main.cmd" < /dev/null
sleep 1
shot run-box
timeout 30 "$V" controlvm $N keyboardputscancode 1c 9c < /dev/null
say "driver started at $(date +%T)"

# screenshots when asked; done when driver-done-main is there (at most 10 minutes from the last sign of life)
alive=$SECONDS
while true; do
    listing=$(grun dir /b "$GUEST" 2>/dev/null | tr -d '\r')
    for want in $(echo "$listing" | grep '^shoot-'); do
        shot "${want#shoot-}"
        grun del "$GUEST\\$want" > /dev/null 2>&1
        alive=$SECONDS
    done
    echo "$listing" | grep -q '^driver-done-main$' && { say "driver done at $(date +%T)"; break; }
    (( SECONDS - alive > 600 )) && give_up driver
    sleep 2
done
timeout 600 "$V" guestcontrol $N copyfrom --recursive --username tester --passwordfile "$PASSWORD" \
    --target-directory "$(cygpath -wa "$RESULTS")" "$GUEST" < /dev/null >> "$LOG" 2>&1
say "copied out: exit $?"

ALANKAR_INSTALLER="$INSTALLER" timeout 1800 bash bench/scripts/runs/clean/run_in_vm.sh uninstall
say "uninstall phase exit $? at $(date +%T)"
mv build/clean-machine/test-uninstall.txt "$RESULTS/"
off
say "pass script exit 0"

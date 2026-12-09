#!/bin/bash
# Wait, at most MINUTES (default and limit 10), until the clean VM's guest execution service runs a command for the
# local user. On timeout: a screenshot in build/clean-machine/shots, and exit 1.  Usage: wait_guest.sh [MINUTES]
export MSYS_NO_PATHCONV=1   # (else Git Bash turns 'cmd /c' into a path, and cmd waits at its prompt)
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
cd /c/dev/alankar || exit 2
MINUTES="${1:-10}"; (( MINUTES > 10 )) && MINUTES=10
PASSWORD="$(cygpath -wa build/clean-machine/tester-password.txt)"
end=$((SECONDS + MINUTES * 60))
while (( SECONDS < end )); do
    if out=$(timeout 60 "$V" guestcontrol alankar-clean-win11 run --username tester --passwordfile "$PASSWORD" \
            --timeout 30000 --exe 'C:\Windows\System32\cmd.exe' -- /c whoami < /dev/null 2>&1); then
        echo "guest service ready after $SECONDS s: $out"; exit 0
    fi
    sleep 20
done
SHOT="build/clean-machine/shots/timeout-$(date +%H%M%S).png"
"$V" controlvm alankar-clean-win11 screenshotpng "$(cygpath -wa "$SHOT")" && echo "not ready after $MINUTES min; screenshot: $SHOT"
echo "last answer: $out"; exit 1

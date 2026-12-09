#!/bin/bash
# Shut the clean VM down from inside Windows, wait at most 10 minutes for it to power off (screenshot if not), then
# take a disk-only snapshot of the switched-off VM.  Usage: snapshot_clean.sh SNAPSHOT_NAME DESCRIPTION
export MSYS_NO_PATHCONV=1
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
N=alankar-clean-win11
cd /c/dev/alankar || exit 2
PASSWORD="$(cygpath -wa build/clean-machine/tester-password.txt)"
echo "shutdown sent $(date +%T)"
timeout 60 "$V" guestcontrol $N run --username tester --passwordfile "$PASSWORD" --timeout 30000 --no-wait-stdout \
    --exe 'C:\Windows\System32\shutdown.exe' -- /s /t 0 < /dev/null
end=$((SECONDS + 600))
while (( SECONDS < end )); do
    state=$(timeout 30 "$V" showvminfo $N --machinereadable < /dev/null | grep '^VMState=')
    [ "$state" = 'VMState="poweroff"' ] && break
    sleep 10
done
if [ "$state" != 'VMState="poweroff"' ]; then
    SHOT="build/clean-machine/shots/shutdown-timeout-$(date +%H%M%S).png"
    timeout 60 "$V" controlvm $N screenshotpng "$(cygpath -wa "$SHOT")" < /dev/null
    echo "not off after 10 min ($state); screenshot: $SHOT"; exit 1
fi
echo "powered off $(date +%T)"
timeout 600 "$V" snapshot $N take "$1" --description "$2" < /dev/null; echo "snapshot exit $?"
timeout 60 "$V" snapshot $N list < /dev/null

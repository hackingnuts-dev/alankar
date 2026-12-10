#!/bin/bash
# Wait (up to MINUTES, default 120) until the clean VM's Guest Additions report a logged-in user, with a screenshot
# every 5 minutes in SHOTS (to see a setup that is stuck on a question).  Usage: wait_for_windows.sh SHOTS [MINUTES]
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
SHOTS="$1"; MINUTES="${2:-120}"; mkdir -p "$SHOTS"
for ((i = 0; i < MINUTES * 2; i++)); do
    users=$("$V" guestproperty get alankar-clean-win11 /VirtualBox/GuestInfo/OS/LoggedInUsers 2>/dev/null)
    if [ "$users" != "No value set!" ] && [ -n "$users" ] && [ "$users" != "Value: 0" ]; then
        echo "ready after $((i / 2)) min: $users"
        "$V" guestproperty get alankar-clean-win11 /VirtualBox/GuestAdd/Version
        "$V" guestproperty get alankar-clean-win11 /VirtualBox/GuestInfo/OS/Product
        exit 0
    fi
    (( i % 10 == 0 )) && "$V" controlvm alankar-clean-win11 screenshotpng "$(cygpath -wa "$SHOTS")\\shot-$((i / 2)).png" 2>/dev/null
    sleep 30
done
echo "not ready after $MINUTES min"; exit 1

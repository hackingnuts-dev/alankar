#!/bin/bash
# As root in the throwaway 'alankar-desk' distribution: Ubuntu's package lists, then how big installing the runtime
# libraries of a standard desktop would be (--assume-no: nothing is installed yet). No -dev packages, no pkg-config.
set -u
apt-get update -qq < /dev/null > /dev/null 2>&1; echo "apt-get update exit $?"
apt-get install --no-install-recommends --assume-no $(cat /mnt/c/dev/alankar/bench/scripts/runs/linux/desk_packages.txt) < /dev/null 2>&1 | grep -E "Need to get|After this operation|NEW packages|^E:"
apt-get install --no-install-recommends --assume-no $(cat /mnt/c/dev/alankar/bench/scripts/runs/linux/desk_packages.txt) < /dev/null 2>&1 | sed -n '/NEW packages/,/upgraded/p' | tr -s ' \n' ' ' | grep -oE "[a-z0-9.+-]*(-dev|pkg-config|pkgconf)[a-z0-9.+-]*" | sort -u | sed 's/^/would bring: /'
echo "done"

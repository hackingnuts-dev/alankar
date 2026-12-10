#!/bin/bash
# As root in a throwaway clean distribution: systemd at boot (as Ubuntu normally has), and a normal user 'tester'
# with no sudo rights. (The distribution is restarted afterwards, for systemd.)
printf '[boot]\nsystemd=true\n' > /etc/wsl.conf
id tester >/dev/null 2>&1 || useradd -m -s /bin/bash tester
loginctl enable-linger tester 2>/dev/null
echo "tester: $(id tester); sudo group: $(id -nG tester | grep -c sudo)"

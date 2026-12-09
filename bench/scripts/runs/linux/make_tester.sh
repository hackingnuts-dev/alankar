#!/bin/bash
# As root in the throwaway clean distribution: a normal user, 'tester', with no sudo rights.
id tester >/dev/null 2>&1 || useradd -m -s /bin/bash tester
loginctl enable-linger tester 2>/dev/null
id tester

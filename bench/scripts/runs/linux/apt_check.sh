#!/bin/bash
ls -la /var/lib/apt/lists/ | head -3; ls /var/lib/apt/lists | wc -l
apt-cache policy python3-venv python3-pip python3.14-venv 2>&1 | grep -E "^[a-z]|Candidate|Installed"
echo "--- simulate"
apt-get -s install python3-venv python3-pip 2>&1 | grep -E "^Inst|newly|NEED|^E:" | head -40

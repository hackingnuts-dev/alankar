#!/bin/bash
# In the throwaway clean distribution only: start systemd at boot, as Ubuntu normally does.
printf '[boot]\nsystemd=true\n' > /etc/wsl.conf
cat /etc/wsl.conf

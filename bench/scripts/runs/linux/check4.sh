#!/bin/bash
for p in libgtk-4-dev libpq-dev libpipewire-0.3-dev libasound2-dev libcups2-dev libdbus-1-dev libatspi2.0-dev libcairo2-dev libicu-dev libpython3-dev libx11-dev libwayland-dev; do dpkg -s $p >/dev/null 2>&1 && echo "ok $p" || echo "MISSING $p"; done
apt-cache policy libocct-modeling-algorithms-dev libocct-data-exchange-dev 2>&1 | head -6
apt-cache search occt | head; apt-cache search opencascade | head
which gcc cc pkg-config; pkg-config --modversion gtk4 libpipewire-0.3 alsa cups dbus-1 atspi-2 cairo icu-uc python3-embed libpq 2>&1
nvidia-smi -L 2>&1 | head -2

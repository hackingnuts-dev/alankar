#!/bin/bash
echo "DISPLAY=$DISPLAY WAYLAND=$WAYLAND_DISPLAY XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR DBUS=$DBUS_SESSION_BUS_ADDRESS"
ls /mnt/wslg 2>&1 | head; ls $XDG_RUNTIME_DIR 2>&1 | head
which dbus-run-session dbus-daemon Xvfb weston at-spi-bus-launcher 2>&1; ls /usr/libexec/ | grep -i -E "spi|dbus" 
pkg-config --variable=gdk_backends gtk4 2>&1; pkg-config --variable=targets gtk4
python3 -c "import gi; print('gi', gi.__version__)" 2>&1
pactl info 2>&1 | head -3; ls /dev/snd 2>&1 | head -3; aplay -l 2>&1 | head -3

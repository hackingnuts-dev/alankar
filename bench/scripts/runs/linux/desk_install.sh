#!/bin/bash
# As root in the throwaway 'alankar-desk' distribution: the runtime libraries of a standard desktop (no -dev, no
# pkg-config), then proof of that.
set -u
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
    $(cat /mnt/c/dev/alankar/bench/scripts/runs/linux/desk_packages.txt) \
    < /dev/null > /tmp/desk_install.log 2>&1
echo "apt-get install exit $?"
echo "-dev packages installed: $(dpkg -l | awk '$1=="ii" && $2 ~ /-dev(:|$)/' | wc -l)"
echo "pkg-config: $(command -v pkg-config || echo none); pkgconf: $(command -v pkgconf || echo none)"
for l in libgtk-4.so.1 libcairo.so.2 libpulse.so.0 libcups.so.2 libspeechd.so.2 libatspi.so.0 libX11.so.6 \
         libfontconfig.so.1 libharfbuzz.so.0 libgdk_pixbuf-2.0.so.0 libdbus-1.so.3 libicuuc.so.74; do
    printf '%s %s\n' "$l" "$(ldconfig -p | grep -q "$l " && echo there || echo MISSING)"
done

#!/bin/bash
# On the dev Ubuntu: what each glibc bridge object (the newest of each in Alankar's cache) and raylib take from
# Linux's own libraries (not glibc's), and whether each is a function (T, W, i) or data.
set -u
MODULES="gtk4 libpulse-simple libpulse speech-dispatcher cups dbus-1 atspi-2 cairo fontconfig freetype2 icu-uc icu-i18n x11 gl glib-2.0 gio-2.0 gobject-2.0 harfbuzz gdk-pixbuf-2.0 xrandr xinerama xcursor xi wayland-client wayland-cursor wayland-egl xkbcommon alsa"
MAP=/tmp/alk_map.txt
for m in $MODULES; do
  for flag in $(pkg-config --libs "$m" 2>/dev/null); do
    case "$flag" in -l*) name=${flag#-l};; *) continue;; esac
    case "$name" in c|m|dl|pthread|rt) continue;; esac
    so=$(ls /usr/lib/x86_64-linux-gnu/lib$name.so 2>/dev/null) || continue
    real=$(readlink -f "$so"); soname=$(objdump -p "$real" | awk '/SONAME/{print $2}')
    nm -D --defined-only "$real" | awk -v s="$soname" 'NF==3 {print $3, $2, s}'
  done
done | sed 's/@[^ ]*//' | sort -u -k1,1 > "$MAP"
echo "symbols known: $(wc -l < "$MAP")"
B="$HOME/.alankar/cache/bridges/linux-bridges"
objects=$(for stem in $(ls "$B" | grep '\.o$' | sed 's/-[0-9a-f]\{16\}\(\.cpp\)\{0,1\}\.o$//' | sort -u); do
            ls -t "$B/$stem"-*.o 2>/dev/null | head -1; done)
objects="$objects $(find "$HOME/.alankar/raylib" -name 'libraylib*.a' 2>/dev/null)"
: > /tmp/alk_all.txt
for o in $objects; do
  nm -u "$o" 2>/dev/null | awk '{print $2}' | sort -u > /tmp/undef.txt
  join /tmp/undef.txt "$MAP" > /tmp/hits.txt
  cat /tmp/hits.txt >> /tmp/alk_all.txt
  [ -s /tmp/hits.txt ] && { echo "== $(basename "$o"): $(awk '{print $3}' /tmp/hits.txt | sort | uniq -c | tr '\n' ' ')"; }
done
echo "== data (not functions) taken from Linux's libraries:"
sort -u /tmp/alk_all.txt | awk '$2 !~ /^[TtWi]$/ {print}'
echo "== in all: $(sort -u /tmp/alk_all.txt | wc -l) symbols from $(sort -u /tmp/alk_all.txt | awk '{print $3}' | sort -u | wc -l) libraries:"
sort -u /tmp/alk_all.txt | awk '{print $3}' | sort | uniq -c

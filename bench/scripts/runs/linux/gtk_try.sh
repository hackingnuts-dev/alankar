#!/bin/bash
set -e
source ~/.venvs/alankar/bin/activate
ldd --version | head -1
python -m ziglang version
d=$(mktemp -d); cd $d
cat > h.c <<'C'
#include <gtk/gtk.h>
#include <stdio.h>
int main(void){ printf("gtk %d.%d\n", gtk_get_major_version(), gtk_get_minor_version()); return 0; }
C
python -m ziglang cc -target x86_64-linux-gnu.2.43 $(pkg-config --cflags gtk4) h.c -o h $(pkg-config --libs gtk4) -L/usr/lib/x86_64-linux-gnu 2>&1 | head -20 || true
ls -la h && ./h && ldd h | head -5

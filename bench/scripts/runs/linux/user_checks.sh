#!/bin/bash
# As 'tester' in a clean distribution (argument: its name, for the output file), with the system's python3 hidden:
# unpack the release, build and run programs that use Linux's own libraries (no -dev packages, no pkg-config here),
# see what a missing library says (not at a terminal; at one, answering no), and install the pillars that need only
# the release.
set -u
NAME="$1"
FROM=/mnt/c/dev/alankar/build/clean-linux
W="$HOME/work"
OUT="$FROM/${NAME}_checks.txt"
exec > "$OUT" 2>&1
echo "distribution: $NAME; user: $(id -un); $(cat "$FROM/COMMIT")"
echo "pkg-config: $(command -v pkg-config || echo none); system python3: $(command -v python3 || echo none)"
echo "-dev packages: $(dpkg -l | awk '$1=="ii" && $2 ~ /-dev(:|$)/ {print $2}' | tr '\n' ' ')"
rm -rf "${W:?}"; mkdir -p "${W:?}/source/test-output"
tar xJf "$FROM/alankar-0.1.0-linux-x64.tar.xz" -C "$W"
tar xf "$FROM/test-tools.tar" -C "$W"
tar xf "$FROM/source.tar" -C "$W/source"
cp "$FROM/COMMIT" "$W/source/COMMIT"
cd "$W"
A=./alankar/bin/alankar
cp /mnt/c/dev/alankar/build/smoke/hello.alk .
$A build hello.alk < /dev/null; echo "build hello exit $?"
./hello < /dev/null; echo "run hello exit $?"
printf 'create a window called Talk\nadd a button called go showing "Go"\n' > window.alk
$A build window.alk < /dev/null; echo "build window exit $?"
printf 'show "making"
report is a new document
add the heading "Hello" to report
save report to "r.pdf"
show "made"
' > pdf.alk
$A build pdf.alk < /dev/null; echo "build pdf exit $?"
./pdf < /dev/null; echo "run pdf exit $? ($(head -c 5 r.pdf 2>/dev/null))"
printf 'show "speaking"
read "hello" aloud
' > speak.alk
$A build speak.alk < /dev/null; echo "build speak exit $?"
echo "--- the window, not at a terminal (10 seconds at most: with GTK there, it opens and waits):"
timeout 10 ./window < /dev/null; echo "run window exit $?"
echo "--- the voice, not at a terminal:"
timeout 30 ./speak < /dev/null; echo "run speak exit $?"
echo "--- the window, at a terminal, answering n:"
printf 'n\n' | timeout 60 script -qec ./window /dev/null; echo "run window at a terminal exit $?"
echo "GTK 4 installed afterwards: $(dpkg -l libgtk-4-1 2>/dev/null | awk '$1=="ii"' | wc -l)"
$A outline window | sed -n '/What it uses from Linux/,/^$/p'
for p in internet records security; do $A install $p --yes < /dev/null > /dev/null 2>&1; echo "install $p exit $?"; done
$A doctor < /dev/null > doctor.txt 2>&1; echo "doctor exit $?"
grep -E "GTK|cairo|CUPS|PulseAudio|speak|X11|AT-SPI|ICU|D-Bus|fontconfig|HarfBuzz|gdk-pixbuf|FreeType" doctor.txt
grep -B1 "Fix: sudo apt" doctor.txt | head -20
echo "--- every fix doctor gives:"
grep "Fix:" doctor.txt | sed 's/^ *//' | sort | uniq -c
echo "fixes naming pip, uv, winget, curl, npm, CMake, Ninja, Node.js or VS Code: $(grep "Fix:" doctor.txt | grep -ciE "pip |uv |winget|curl|npm|cmake|ninja|node|code\.visualstudio")"
echo "lines naming pkg-config or a -dev package: $(grep -cE "pkg-config|[a-z0-9]-dev\b" doctor.txt)"
echo "--- CMake and Ninja, Alankar's own download (what 'alankar install design' and 'install speech' use):"
./alankar/python/bin/python3 -I -c "
from alankar.tools.install import build_tools_downloads, build_tools_said, linux_build_tools
import subprocess
build_tools_said()
cmake, ninja = linux_build_tools()
print(cmake); print(ninja)
print(subprocess.run([str(cmake), '--version'], capture_output=True, text=True).stdout.splitlines()[0])
print('ninja', subprocess.run([str(ninja), '--version'], capture_output=True, text=True).stdout.strip())
print('still to download:', build_tools_downloads())
" < /dev/null; echo "build tools exit $?"

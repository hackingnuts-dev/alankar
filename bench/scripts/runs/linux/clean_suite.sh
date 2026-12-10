#!/bin/bash
# Run as root in the fresh 'alankar-clean' distribution: unpack the release, hide the system's Python, build and run
# a program, then the full suite with the release's Python and the test tools beside it.
set -u
FROM=/mnt/c/dev/alankar/build/clean-linux
W=/root/work
OUT="$FROM/clean_suite.txt"
rm -rf "${W:?}"; mkdir -p "${W:?}/source" "${W:?}/home"
tar xJf "$FROM/alankar-0.1.0-linux-x64.tar.xz" -C "$W"
tar xf "$FROM/test-tools.tar" -C "$W"
tar xf "$FROM/source.tar" -C "$W/source"
cp "$FROM/COMMIT" "$W/source/COMMIT"
mkdir -p "$W/source/test-output"   # (pytest makes --basetemp, not the folder it is in)
# (no system Python: what Alankar needs is its own)
mkdir -p /root/hidden-python
for f in /usr/bin/python3*; do [ -e "$f" ] && mv "$f" /root/hidden-python/; done
echo "system python3: $(command -v python3 || echo none)"
export HOME="$W/home" ALANKAR_HOME="$W/home/.alankar"
cd "$W"
cp /mnt/c/dev/alankar/build/smoke/hello.alk .
./alankar/bin/alankar build hello.alk < /dev/null; echo "build exit $?"
./hello < /dev/null; echo "run exit $?"
# (the pillars that 'alankar install' sets up with only the release: a pinned download, then Zig)
for p in internet records security; do ./alankar/bin/alankar install $p --yes < /dev/null > /dev/null 2>&1; echo "install $p exit $?"; done
# (Ubuntu's own python3 back for the suite: one edge-case test runs it as an outside program, python3 -m http.server)
mv /root/hidden-python/* /usr/bin/ 2>/dev/null
echo "system python3 for the suite: $(command -v python3); systemd: $(ps -p 1 -o comm=)"
timeout 10800 ./alankar/python/bin/python3 -I /mnt/c/dev/alankar/bench/scripts/runs/release_suite.py \
    "$W/alankar" "$W/linux-test-tools" "$W/source" "$W/source/test-output/full" < /dev/null > "$OUT" 2>&1
echo "exit $?" >> "$OUT"
tail -3 "$OUT"

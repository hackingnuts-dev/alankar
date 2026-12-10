#!/bin/bash
# Unpack the Linux release afresh and build a program with nothing else: no system Python on PATH, a new home.
set -u
WORK="$HOME/alankar-smoke"
rm -rf "${WORK:?}"; mkdir -p "${WORK:?}/home"
tar xJf "$HOME/alankar-release/alankar-0.1.0-linux-x64.tar.xz" -C "$WORK"
cp /mnt/c/dev/alankar/build/smoke/hello.alk "$WORK/"
cd "$WORK"
mkdir -p "$WORK/emptybin"
env -i HOME="$WORK/home" PATH="$WORK/emptybin:/usr/bin:/bin" ALANKAR_HOME="$WORK/home/.alankar" sh -c '
  echo "python3 on PATH: $(command -v python3 || echo none)"
  ./alankar/bin/alankar build hello.alk < /dev/null; echo "build exit $?"
  ./hello < /dev/null; echo "run exit $?"
  ldd ./hello 2>&1 | head -5'

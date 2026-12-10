#!/bin/bash
# Unpack python-build-standalone in its own folder and report what it is linked with.
set -u
ARCHIVE="${ALANKAR_WINDOWS_HOME:?set to your Windows home, as /mnt/c/Users/NAME}/.alankar/cache/pbs-3.14.10-20261201/cpython-3.14.10+20261201-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
DIR="$HOME/pbs-check"
rm -rf "${DIR:?}"; mkdir -p "${DIR:?}"
tar xzf "$ARCHIVE" -C "$DIR"
PY="$DIR/python/bin/python3"
"$PY" -I -c "import sys, readline; print(sys.version); print('readline backend:', readline.backend, readline._READLINE_LIBRARY_VERSION)" < /dev/null
echo "--- libraries it loads:"
ldd "$PY" | sed 's/ (0x.*//'
ldd "$DIR"/python/lib/libpython3*.so* 2>/dev/null | sed 's/ (0x.*//'
echo "--- extension modules beside it:"
ls "$DIR/python/lib/python3.14/lib-dynload" | head -50
echo "--- GPL text inside the library:"
grep -c "GNU Readline" "$DIR"/python/lib/libpython3*.so* "$PY" 2>/dev/null
echo "--- glibc symbol versions needed (newest):"
objdump -T "$DIR"/python/lib/libpython3*.so* "$PY" 2>/dev/null | grep -o "GLIBC_[0-9.]*" | sort -uV | tail -2
du -sh "$DIR/python"

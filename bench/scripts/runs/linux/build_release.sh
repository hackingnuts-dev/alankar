#!/bin/bash
# Build the Linux release from the Windows working copy, on WSL's own disk.
set -u
SRC=/mnt/c/dev/alankar
R="${ALANKAR_RELEASE_DIR:-$HOME/alankar-release}"   # (ALANKAR_RELEASE_DIR: build elsewhere, never over a published release)
OUT="$R/linux"
mkdir -p "$HOME/.alankar/cache" "$R"
cp -n "${ALANKAR_WINDOWS_HOME:?set to your Windows home, as /mnt/c/Users/NAME}/.alankar/cache/pbs-3.14.10-20261201/"*.tar.gz "$HOME/.alankar/cache/"
cd "$SRC" || exit 1
echo "$(git log -1 --oneline) (+ uncommitted changes: $(git status --short | grep -v '^??' | wc -l) files)"
timeout 3600 "$HOME/.venvs/alankar/bin/python" -m alankar.tools.release linux "$OUT" < /dev/null
echo "exit $?"
du -sh "$OUT" "$OUT"/python/lib/python3.14/site-packages/* 2>/dev/null | sort -h | tail -6
ls -l "$R/"

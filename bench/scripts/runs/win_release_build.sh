#!/bin/bash
# Build the Windows release from the committed checkout, then its installer and the .tar.xz 'alankar upgrade' uses.
# Output: build/release-0.1/windows (the release folder) and build/release-0.1/dist (what is published).
cd /c/dev/alankar || exit 2
R=${ALANKAR_RELEASE_DIR:-build/release-0.1}   # (ALANKAR_RELEASE_DIR: build elsewhere, never over a published release)
OUT=$R/windows
DIST=$R/dist
echo "$(git log -1 --oneline); changed tracked files: $(git status --short --untracked-files=no | wc -l)"
rm -rf "${OUT:?}" "${DIST:?}"
mkdir -p "$R"
timeout 5400 .venv/Scripts/python -m alankar.tools.release windows "$OUT" < /dev/null
echo "release exit $?"
timeout 3600 .venv/Scripts/python -m alankar.tools.release installer "$OUT" "$DIST" < /dev/null
echo "installer exit $?"
ls -l "$DIST"
du -sh "$OUT"

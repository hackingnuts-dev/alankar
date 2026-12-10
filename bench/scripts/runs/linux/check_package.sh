#!/bin/bash
# Unpack the Linux package into a fresh folder and check its installed layout (alankar/versions/X.Y.Z, current,
# bin/alankar) and launcher: the version, 'doctor --core', and a program built and run, through a symlink too.
set -u
PACKAGE="${ALANKAR_RELEASE_DIR:-$HOME/alankar-release}/alankar-0.1.0-linux-x64.tar.xz"
TOP="$HOME/package-check"
rm -rf "$TOP" && mkdir -p "$TOP"
sha256sum "$PACKAGE"
tar -xf "$PACKAGE" -C "$TOP" || exit 2
ls "$TOP/alankar" "$TOP/alankar/versions"
echo "current: $(cat "$TOP/alankar/current")"
A="$TOP/alankar/bin/alankar"
"$A" --version < /dev/null
timeout 900 "$A" doctor --core < /dev/null | tail -4
echo "doctor exit ${PIPESTATUS[0]}"
mkdir -p "$TOP/try" && printf 'show "Hello from the package"\n' > "$TOP/try/hello.alk"
ln -sf "$A" "$TOP/alankar-link"
(cd "$TOP/try" && timeout 600 "$TOP/alankar-link" run hello.alk < /dev/null)
echo "run exit $?"

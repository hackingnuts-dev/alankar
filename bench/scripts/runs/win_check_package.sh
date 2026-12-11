#!/bin/bash
# Unpack the Windows upgrade archive (laid out as an installed Alankar: versions\X.Y.Z, current, alankar.cmd) into
# a fresh folder and check its launcher: the version, 'doctor --core', and a program built and run.
cd /c/dev/alankar || exit 2
R=${ALANKAR_RELEASE_DIR:-build/release-0.1}
V=$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml | head -1)   # this checkout's version
TOP=$R/package-check
rm -rf "${TOP:?}" && mkdir -p "${TOP:?}"
tar -xf "$R/dist/alankar-$V-windows-x64.tar.xz" -C "$TOP" || exit 2
ls "$TOP/alankar" "$TOP/alankar/versions"
echo "current: $(cat "$TOP/alankar/current")"
A="$(cygpath -wa "$TOP/alankar/alankar.cmd")"
cmd //c "$A" --version < /dev/null
timeout 900 cmd //c "$A" doctor --core < /dev/null | tail -4
mkdir -p "$TOP/try" && printf 'show "Hello from the package"\n' > "$TOP/try/hello.alk"
(cd "$TOP/try" && timeout 600 cmd //c "$A" run hello.alk < /dev/null)
echo "run exit $?"

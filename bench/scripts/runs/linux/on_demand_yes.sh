#!/bin/bash
# Pillars on demand, answering yes: a game in a new Alankar home (raylib's pinned source linked into its cache from
# the usual one, so it is checked but not downloaded again); the build carries on once raylib is built.
set -u
W="$HOME/on-demand-yes"
rm -rf "${W:?}"; mkdir -p "${W:?}/home/cache"
ln "$HOME/.alankar/cache/raylib-6.2.tar.gz" "$W/home/cache/" || cp "$HOME/.alankar/cache/raylib-6.2.tar.gz" "$W/home/cache/"
cp /mnt/c/dev/alankar/examples/coin_run/*.alk /mnt/c/dev/alankar/examples/coin_run/*.png /mnt/c/dev/alankar/examples/coin_run/*.wav "$W/"
cd "$W" || exit 2
ls
printf 'yes\n' | ALANKAR_HOME="$W/home" timeout 900 script -qec "$HOME/.venvs/alankar/bin/python -m alankar build $(ls *.alk | head -1)" /dev/null
echo "(exit $?)"
ls -la "$W" | grep -v "\.alk$"

#!/bin/bash
# Pillars on demand in a real terminal (script gives it one): a new Alankar home, so the design pillar is missing;
# the answer to "Download it?" is no, so nothing is downloaded and the build stops with the command.
set -u
W="$HOME/on-demand"
rm -rf "${W:?}"; mkdir -p "${W:?}"
cp /mnt/c/dev/alankar/examples/bracket/bracket.alk "$W/"
cd "$W" || exit 2
echo "--- with a terminal, answering no:"
printf 'no\n' | ALANKAR_HOME="$W/home" timeout 300 script -qec "$HOME/.venvs/alankar/bin/python -m alankar build bracket.alk" /dev/null
echo "(exit $?)"
echo "--- with --no-input:"
ALANKAR_HOME="$W/home" timeout 300 script -qec "$HOME/.venvs/alankar/bin/python -m alankar build --no-input bracket.alk" /dev/null < /dev/null
echo "(exit $?)"
echo "--- downloaded into the new home's cache:"
ls -la "$W/home/cache" 2>&1 | head

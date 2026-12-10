#!/bin/bash
# In the working Ubuntu: the Linux test tools beside the release, then both copied to the Windows disk for the clean
# distribution to read.
set -u
cd /mnt/c/dev/alankar || exit 1
timeout 1800 "$HOME/.venvs/alankar/bin/python" -m alankar.tools.release test-tools "$HOME/alankar-release/linux" < /dev/null
echo "exit $?"
du -sh "$HOME/alankar-release/linux-test-tools"
tar cf /mnt/c/dev/alankar/build/clean-linux/test-tools.tar -C "$HOME/alankar-release" linux-test-tools
cp "$HOME/alankar-release/alankar-0.1.0-linux-x64.tar.xz" /mnt/c/dev/alankar/build/clean-linux/
ls -l /mnt/c/dev/alankar/build/clean-linux/

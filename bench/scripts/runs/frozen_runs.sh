#!/bin/bash
# Item 3: both full suites on one frozen commit, no edits while they run. Windows (the .venv, in the checkout) and
# Linux (a native clone of the same commit on the dev Ubuntu) together; then the two clean Ubuntu setups, from the
# release built from that commit.
cd /c/dev/alankar || exit 2
O=bench/scripts/out/full-windows.txt
S=/c/dev/alankar/bench/scripts/runs
# the release the clean setups use, from this same commit
MSYS_NO_PATHCONV=1 timeout 3700 wsl.exe -d Ubuntu --exec bash /mnt/c/dev/alankar/bench/scripts/runs/linux/build_release.sh < /dev/null 2>&1 | tail -3
D=build/clean-linux; git archive -o $D/source.tar HEAD && git log -1 --format="%h %s" > $D/COMMIT
MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu --exec cp $HOME/alankar-release/alankar-0.1.0-linux-x64.tar.xz /mnt/c/dev/alankar/build/clean-linux/ < /dev/null
ls -l --time-style=+%H:%M:%S $D | grep -v txt
{ git log -1 --oneline; echo "at the start, changed tracked files: $(git status --short --untracked-files=no | wc -l)"; } > $O
# (the Windows suite first, then the Linux clone suite: never at the same time, as the owner's rule says; the
# Windows automation tests send real keystrokes, which can land in a WSLg window)
rm -rf test-output/full-windows
timeout 14400 .venv/Scripts/python -m pytest tests -q -p no:cacheprovider -rs --basetemp=test-output/full-windows < /dev/null >> $O 2>&1
echo "exit $?" >> $O
{ echo "at the end: $(git log -1 --oneline); changed tracked files: $(git status --short --untracked-files=no | wc -l)"; } >> $O
MSYS_NO_PATHCONV=1 timeout 9000 wsl.exe -d Ubuntu --exec bash /mnt/c/dev/alankar/bench/scripts/runs/linux/clone_suite.sh < /dev/null
echo "windows: $(tail -4 $O | head -1)"
echo "linux: $(tail -2 $S/linux/clone_suite.txt | head -1)"
timeout 25000 bash $S/linux/two_clean.sh < /dev/null

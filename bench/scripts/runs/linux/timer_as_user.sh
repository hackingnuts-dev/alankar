#!/bin/bash
# As 'tester' (a normal user, in its own login session): unpack the release and run the timer test alone.
set -u
FROM=/mnt/c/dev/alankar/build/clean-linux
W="$HOME/work"
rm -rf "${W:?}"; mkdir -p "${W:?}/source/test-output"
tar xJf "$FROM/alankar-0.1.0-linux-x64.tar.xz" -C "$W"
tar xf "$FROM/test-tools.tar" -C "$W"
tar xf "$FROM/source.tar" -C "$W/source"
cp "$FROM/COMMIT" "$W/source/COMMIT"
echo "user: $(id -un); systemd --user: $(systemctl --user is-system-running 2>&1)"
cd "$W"
timeout 600 ./alankar/python/bin/python3 -I /mnt/c/dev/alankar/bench/scripts/runs/release_suite.py \
    "$W/alankar" "$W/linux-test-tools" "$W/source" "$W/source/test-output/timer" \
    -k "test_a_timer_that_is_due_runs_the_program" < /dev/null 2>&1 | tail -15

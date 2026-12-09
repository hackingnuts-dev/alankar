#!/bin/bash
# The bundle and pillars-on-demand tests on Linux, from the Windows working tree.
cd /mnt/c/dev/alankar || exit 2
timeout 600 "$HOME/.venvs/alankar/bin/python" -m pytest tests/test_bundle.py tests/test_pillars_on_demand.py -q \
    -p no:cacheprovider --basetemp="$HOME/bt-bundle"

#!/bin/bash
# Run test_system.py's graphics-card test again (three times) in the Linux clone, and show what NVML says of the
# card's clocks and performance state each time.
cd "$HOME/alankar-clone" || exit 2
git log -1 --oneline
for i in 1 2 3; do
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,utilization.gpu --format=csv,noheader < /dev/null
    timeout 600 "$HOME/.venvs/alankar/bin/python" -m pytest tests/test_system.py -q -p no:cacheprovider \
        -k "test_the_graphics_card" --basetemp="$HOME/pt-gpu-$i" < /dev/null | tail -2
done

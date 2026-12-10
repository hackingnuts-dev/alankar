#!/bin/bash
set -euo pipefail
cd /mnt/c/dev/alankar
~/.local/bin/uv pip compile pyproject.toml --extra dev --universal --python-version 3.14 \
  --constraints /mnt/c/dev/alankar/bench/scripts/runs/linux/windows-constraints.txt \
  --generate-hashes --no-header --no-annotate -o /tmp/requirements.lock 2>&1 | tail -3
grep -E "^[a-zA-Z]" /tmp/requirements.lock
wc -l /tmp/requirements.lock

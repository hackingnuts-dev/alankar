#!/bin/bash
cd /mnt/c/dev/alankar
UV=$(command -v uv || echo ~/.local/bin/uv)
timeout 600 "$UV" pip install --python ~/.venvs/alankar --require-hashes -r requirements-linux-build.lock < /dev/null 2>&1 | tail -5
~/.venvs/alankar/bin/cmake --version | head -1
~/.venvs/alankar/bin/ninja --version

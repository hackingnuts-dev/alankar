#!/bin/bash
set -euo pipefail
export PATH=~/.local/bin:$PATH
uv venv --python /usr/bin/python3.14 ~/.venvs/alankar 2>&1 | tail -1
cd /mnt/c/dev/alankar
uv pip sync --python ~/.venvs/alankar requirements.lock 2>&1 | tail -3
uv pip install --python ~/.venvs/alankar --no-deps -e . 2>&1 | tail -2
~/.venvs/alankar/bin/python -c "import llvmlite.binding as l; l.initialize_native_target(); print(l.get_process_triple())"
~/.venvs/alankar/bin/python -m ziglang version

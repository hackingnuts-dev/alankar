#!/bin/bash
# The dev Ubuntu's venv brought to the lock files (Capstone added), as requirements.lock's header says.
set -u
cd /mnt/c/dev/alankar || exit 2
V="$HOME/.venvs/alankar"
UV="$HOME/.local/bin/uv"
timeout 900 "$UV" pip sync --python "$V" requirements.lock < /dev/null || exit 3
timeout 900 "$UV" pip install --python "$V" --require-hashes -r requirements-linux-build.lock < /dev/null || exit 4
timeout 900 "$UV" pip install -q --python "$V" --no-deps -e . < /dev/null || exit 5
timeout 60 "$V/bin/python" -I -c "import capstone; print('capstone', capstone.__version__, capstone.__file__)" < /dev/null
timeout 600 "$V/bin/python" -m pytest tests/test_understand.py -q -p no:cacheprovider \
  --basetemp="$HOME/bt-understand" < /dev/null 2>&1 | tail -3

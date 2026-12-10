#!/bin/bash
# Some tests, on Linux, from the Windows checkout: pytest.sh OUTPUT-NAME pytest-arguments...
OUT=/mnt/c/dev/alankar/bench/scripts/runs/linux/$1.txt
shift
cd /mnt/c/dev/alankar || exit 2
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
rm -rf "${HOME:?}/alk-tmp-some"
"$HOME/.venvs/alankar/bin/python" -m pytest -q -p no:cacheprovider --basetemp="$HOME/alk-tmp-some" -rs "$@" > "$OUT" 2>&1
echo "exit $?" >> "$OUT"

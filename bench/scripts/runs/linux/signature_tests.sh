#!/bin/bash
# The signature, secret-key and catalogue tests on Linux, from the Windows working tree; then the library's size,
# exports and whether it names this computer's home folder.
cd /mnt/c/dev/alankar || exit 2
rm -rf "${HOME:?}/.alankar/signatures"
timeout 900 "$HOME/.venvs/alankar/bin/python" -m pytest tests/test_signatures.py tests/test_secrets_check.py \
    tests/test_concept_catalogue.py tests/test_bundle.py tests/test_pillars_on_demand.py -q -p no:cacheprovider \
    --basetemp="$HOME/bt-signatures"
echo "(exit $?)"
f=$(ls "$HOME"/.alankar/signatures/*/libalankar_signatures.so)
ls -l "$f"; objdump -T "$f" | grep -c " alankar_"; objdump -p "$f" | grep NEEDED
echo "home path mentions: $(grep -c -a "$HOME" "$f")"

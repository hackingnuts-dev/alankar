#!/bin/bash
# As 'tester' in alankar-desk, after user_checks.sh unpacked the release into ~/work: install the AI pillar the way
# a person does (alankar install ai, answering yes when it asks), then run the AI tests with the release's Python.
# Into build/clean-linux/alankar-desk_ai.txt.
set -u
FROM=/mnt/c/dev/alankar/build/clean-linux
W="$HOME/work"
OUT="$FROM/alankar-desk_ai.txt"
exec > "$OUT" 2>&1
echo "distribution: alankar-desk; user: $(id -un); $(cat "$FROM/COMMIT")"
echo "pkg-config: $(command -v pkg-config || echo none); libstdc++ headers: $(ls -d /usr/include/c++/* 2>/dev/null || echo none)"
echo "NVIDIA driver (WSL's): $(ls /usr/lib/wsl/lib/libcuda.so.1 2>/dev/null || echo none)"
cd "$W" || exit 2
A=./alankar/bin/alankar
echo "--- alankar install ai, answering yes:"
start=$(date +%s)
printf 'yes\n' | timeout 7200 $A install ai; echo "install ai exit $? ($(( $(date +%s) - start )) s)"
echo "--- what it put in ~/.alankar:"
du -sh ~/.alankar/libtorch/* ~/.alankar/data/* 2>/dev/null
echo "--- doctor's AI section:"
$A doctor < /dev/null 2>&1 | sed -n '/^Networks/,/^$/p'
echo "--- the handwritten digits example (examples/handwritten_digits.alk), built and run:"
cp "$W/source/examples/handwritten_digits.alk" digits.alk
$A build digits.alk < /dev/null; echo "build digits exit $?"
start=$(date +%s)
timeout 900 ./digits < /dev/null 2>&1 | grep -v "^ *[0-9]*%" | tail -6; echo "run digits exit ${PIPESTATUS[0]} ($(( $(date +%s) - start )) s)"
ls -la digits | cut -d' ' -f5-; ls | grep -c "\.so" | sed 's/^/libraries beside it: /'
echo "--- alankar install games (raylib's source: pictures are read with its stb_image), answering yes:"
printf 'yes\n' | timeout 1800 $A install games 2>&1 | grep -v "%)"; echo "install games exit ${PIPESTATUS[1]}"
echo "--- the AI tests, with the release's Python:"
timeout 5400 ./alankar/python/bin/python3 -I /mnt/c/dev/alankar/bench/scripts/runs/release_suite.py \
    "$W/alankar" "$W/linux-test-tools" "$W/source" "$W/source/test-output/ai" \
    test_ai.py test_place_libraries.py test_ai_writer.py test_ask_ai.py test_doctor.py test_learning_docs.py < /dev/null
echo "ai tests exit $?"

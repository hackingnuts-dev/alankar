#!/bin/bash
cd /mnt/c/dev/alankar
export PYTHONPYCACHEPREFIX="$HOME/.cache/alankar-pyc"
rm -rf ~/alk-tmp-inet; timeout 600 ~/.venvs/alankar/bin/python -m pytest tests/test_mocking.py tests/test_more.py tests/test_together.py -k "test_pretend_files_pages_and_answers_while_testing or test_getting_a_page or test_no_answer_is_a_failure or test_a_failure_while_meanwhile_steps_run_still_waits_and_stops" -q -p no:cacheprovider --basetemp=$HOME/alk-tmp-inet -rfEs < /dev/null 2>&1 | grep -E "passed|failed|^E  |SKIPPED" | head -8

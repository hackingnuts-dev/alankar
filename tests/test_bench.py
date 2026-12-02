"""alankar bench: the same programs in Alankar and C++, timed."""

import pytest

from alankar.compiler import analyse, read_source
from alankar.errors import BuildError
from alankar.tools.bench import BENCH_DIR, TASKS, Timing, difference, run, table


def test_every_task_has_both_programs_and_the_alankar_one_has_no_mistakes():
    for name, _ in TASKS:
        assert (BENCH_DIR / f"{name}.cpp").exists(), name
        assert not analyse(read_source(BENCH_DIR / f"{name}.alk"), BENCH_DIR / f"{name}.alk").problems, name


def test_the_table_says_how_much_slower_or_faster():
    results = [Timing("Sorting", "sort", 0.1, 0.15), Timing("Primes", "primes", 0.2, 0.19),
               Timing("Text", "text", 0.1, 0.2, same_answers=False, problem="different answers")]
    assert difference(results[0]) == "1.50x slower (+50%)"
    assert difference(results[1]) == "1.05x faster (-5%)"
    results[0].clang = 0.075
    assert difference(results[0], results[0].clang_ratio) == "2.00x slower (+100%)"
    shown = table(results)
    assert shown.splitlines()[0].split() == ["Task", "MSVC", "C++", "clang", "C++", "Alankar", "Alankar", "vs", "MSVC",
                                             "Alankar", "vs", "clang"]
    assert "Against Microsoft C++ (cl /O2): within the plan's 10% target on 1 of 3 tasks" in shown
    assert "Against clang C++ (-O3 -march=native): within the plan's 10% target on 0 of 1 tasks" in shown
    assert "* Text: different answers" in shown


def _have_cl() -> bool:
    try:
        from alankar.tools.bench import _msvc_environment
        _msvc_environment()
        return True
    except BuildError:
        return False


@pytest.mark.skipif(not _have_cl(), reason="Microsoft's C++ compiler isn't installed")
def test_both_versions_of_a_task_build_run_and_agree():
    [timing] = run(runs=1, only="primes", progress=lambda message: None)
    assert not timing.problem and timing.same_answers
    assert timing.cpp > 0 and timing.alankar > 0 and timing.clang > 0


def test_the_games_speed_test_presses_keys_and_judges_fairly():
    from alankar.tools.bench_games import Side, keys, report
    script = keys(600)
    assert script.startswith("2:key 262 down") and "362:key 263 down" in script and "30:key 32 down" in script
    assert all(event.split(":")[0].isdigit() for event in script.split("; "))
    frame = {"fps": 2800.0, "frame_mean_ms": 0.35, "frame_p99_ms": 0.7, "frame_max_ms": 1.0, "work_mean_ms": 0.01,
             "work_p99_ms": 0.02, "work_max_ms": 0.05}
    steady = {**frame, "fps": 59.9, "frame_p99_ms": 16.8, "frame_max_ms": 17.0}
    alankar, cpp = Side([frame], steady), Side([{**frame, "frame_mean_ms": 0.30}], steady)
    said = report(alankar, cpp, "a card", True, 1)
    assert "1.17 times as long" in said and "NOT met" in said and "pixel for pixel" in said
    assert "PROBLEM" in report(cpp, cpp, "a card", False, 1)

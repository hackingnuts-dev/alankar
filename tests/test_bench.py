"""alankar bench: the same programs in Alankar and C++, timed."""

import pytest

from alankar.compiler import analyse, read_source
from alankar.errors import BuildError
from alankar.tools.bench import BENCH_DIR, ON_LINUX, TASKS, Timing, difference, run, table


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
    if ON_LINUX:  # (both are clang: with glibc, and static with musl)
        assert shown.splitlines()[0].split() == ["Task", "clang", "C++", "(glibc)", "clang", "C++", "(musl)", "Alankar",
                                                 "Alankar", "vs", "clang", "(glibc)", "Alankar", "vs", "clang", "(musl)"]
        first, second = "clang C++ with glibc (-O3 -march=native)", ("clang C++ with musl, static like Alankar (-O3 "
                                                                       "-march=native)")
    else:
        assert shown.splitlines()[0].split() == ["Task", "MSVC", "C++", "clang", "C++", "Alankar", "Alankar", "vs",
                                                 "MSVC", "Alankar", "vs", "clang"]
        first, second = "Microsoft C++ (cl /O2)", "clang C++ (-O3 -march=native)"
    assert f"Against {first}: within the plan's 10% target on 1 of 3 tasks" in shown
    assert f"Against {second}: within the plan's 10% target on 0 of 1 tasks" in shown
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


@pytest.mark.skipif(not _have_cl(), reason="Microsoft's C++ compiler isn't installed")
def test_the_web_speed_test_compares_the_same_website(monkeypatch):
    """The C++ booking website gives byte for byte the same answers as the Alankar one, and both are timed."""
    from alankar.tools import bench_web
    monkeypatch.setattr(bench_web, "BOOKINGS", 20)
    monkeypatch.setattr(bench_web, "ADDRESSES", bench_web.ADDRESSES[:2])
    alankar, cpp, differ = bench_web.run(1, seconds=1, connections=4)
    assert differ == []
    for server in [alankar, cpp] + ([alankar.clang] if alankar.clang else []):
        for address, _ in bench_web.ADDRESSES:
            assert server.best(address)["per_second"] > 0 and server.best(address)["wrong"] == 0
    said = bench_web.report(alankar, cpp, 1, 1, 4)
    assert "byte for byte" in said and "`/list`" in said
    if alankar.clang:
        assert "Alankar / clang" in said and "Against clang C++" in said


def test_the_web_speed_test_judges_fairly():
    from alankar.tools.bench_web import ADDRESSES, Server, report
    alankar, cpp = (Server(name, [], 0, {}, BENCH_DIR) for name in ("Alankar", "C++"))
    for address, _ in ADDRESSES:
        alankar.runs[address] = [{"per_second": 800.0, "wrong": 0, "p99_ms": 2.0}]
        cpp.runs[address] = [{"per_second": 1000.0, "wrong": 0, "p99_ms": 1.0}]
    said = report(alankar, cpp, 1, 5, 32)
    assert "| 800 | 1,000 | 0.80 |" in said and "0.80 times as many" in said and "NOT met" in said
    alankar.runs["/"] = [{"per_second": 1000.0, "wrong": 3, "p99_ms": 1.0}]
    assert "PROBLEM: 3 requests went wrong" in report(alankar, cpp, 1, 5, 32)
    alankar.runs["/"] = [{"per_second": 800.0, "wrong": 0, "p99_ms": 2.0}]
    alankar.clang = Server("clang C++", [], 0, {}, BENCH_DIR)
    for address, _ in ADDRESSES:
        alankar.clang.runs[address] = [{"per_second": 700.0, "wrong": 0, "p99_ms": 1.5}]
    said = report(alankar, cpp, 1, 5, 32)
    assert "| 800 | 1,000 | 700 | 0.80 | 1.14 |" in said
    assert "Against clang C++ (-O3 -march=native -std=c++17), Alankar answers 1.14 times" in said


def test_the_media_speed_test_judges_fairly():
    from alankar.tools.bench_games import Side
    from alankar.tools.bench_media import report
    frame = {"fps": 700.0, "frame_mean_ms": 1.5, "frame_p99_ms": 2.0, "frame_max_ms": 3.0, "work_mean_ms": 1.3,
             "work_p99_ms": 1.9, "work_max_ms": 2.5}
    steady = {**frame, "fps": 59.7, "frame_p99_ms": 16.8, "frame_max_ms": 70.0}
    alankar, cpp = Side([frame], steady), Side([{**frame, "frame_mean_ms": 1.2}], steady)
    said = report(alankar, cpp, True, 1)
    assert "1.25 times as long" in said and "NOT met" in said and "pixel for pixel" in said
    assert "PROBLEM" in report(cpp, cpp, False, 1) and "met)" in report(cpp, cpp, False, 1)


def test_the_media_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "video_player.alk")).problems


def test_the_science_speed_test_judges_fairly():
    from alankar.tools.bench_science import close_enough, report
    printed = "1 2026-12-03 09:39:41 2026-12-03 09:40:43 2026-12-03 09:41:44 11.09\n1 passes\n"
    nudged = printed.replace("09:40:43", "09:40:44")
    found = {"passes": (0.60, printed), "passes_cpp": (0.50, printed), "passes_clang": (0.55, nudged)}
    said = report(found, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "exactly the same passes" in said
    assert "to within a second" in said
    assert close_enough(nudged, printed) and not close_enough(printed.replace("09:40:43", "09:40:46"), printed)
    found["passes"] = (0.50, nudged)
    assert "PROBLEM" in report(found, 1) and "1.00 times as long" in report(found, 1)


def test_the_science_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "passes.alk")).problems


def test_the_design_speed_test_judges_fairly():
    from alankar.tools.bench_design import report, same_models
    printed = "22624.5575794782\n1290183.22345277\n46465.7082647117\n"
    nudged = printed.replace("22624.5575794782", "22624.5575794783")
    assert same_models(nudged, printed) and not same_models(printed.replace("22624.55", "22624.56"), printed)
    assert not same_models("1\n2\n", "1\n2\n")  # (all three models, or it isn't the same work)
    said = report({"design": (6.0, printed), "design_cpp": (5.0, nudged)}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "the same models" in said
    said = report({"design": (5.0, printed.replace("46465", "46466")), "design_cpp": (5.0, printed)}, 1)
    assert "PROBLEM" in said and "1.00 times as long" in said


def test_the_design_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "design.alk")).problems



def test_the_system_speed_test_judges_fairly():
    from alankar.tools.bench_system import KINDS, parse, report, same_computer
    printed = "".join(f"{kind} 0.5\n" for kind in KINDS) + "24\n63.4577178955078\n1\n1\n4\n"
    times, facts = parse(printed)
    assert times == {kind: 0.5 for kind in KINDS} and facts == ["24", "63.4577178955078", "1", "1", "4"]
    assert same_computer(facts, facts) and not same_computer(facts, ["12", *facts[1:]])
    assert not same_computer(facts[:4], facts[:4])  # (every fact, or it can't be told it read the same computer)
    slower = {kind: 0.6 for kind in KINDS}
    said = report({"system": (slower, facts), "system_cpp": (times, facts)}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "the same threads" in said
    said = report({"system": (times, facts), "system_cpp": (times, ["24", "31.7", "1", "1", "4"])}, 1)
    assert "PROBLEM" in said and "1.00 times as long" in said and "met)" in said


def test_the_system_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "system.alk")).problems


def test_the_security_speed_test_judges_fairly():
    from alankar.tools.bench_security import KINDS, parse, report, same_work
    digest = "ab" * 32
    printed = "".join(f"{kind} 0.5\n" for kind in KINDS) + f"{digest}\n{digest}\nyes\nyes\n"
    times, facts = parse(printed)
    assert times == {kind: 0.5 for kind in KINDS} and facts == [digest, digest, "yes", "yes"]
    assert same_work(facts, facts, digest) and not same_work(facts, facts, "cd" * 32)
    assert not same_work([digest, "cd" * 32, "yes", "yes"], [digest, "cd" * 32, "yes", "yes"])  # (copy differs)
    assert not same_work([digest, digest, "no", "yes"], [digest, digest, "no", "yes"])  # (signature fails)
    assert not same_work(facts[:3], facts[:3])
    slower = {kind: 0.6 for kind in KINDS}
    said = report({"security": (slower, facts), "security_cpp": (times, facts), "expected": digest}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "Both did the same work" in said
    said = report({"security": (times, facts), "security_cpp": (times, [digest, digest, "yes", "no"]),
                   "expected": digest}, 1)
    assert "PROBLEM" in said and "1.00 times as long" in said and "met)" in said


def test_the_security_speed_test_program_has_no_mistakes():
    analysis = analyse(read_source(BENCH_DIR / "security.alk"))
    assert not analysis.problems


def test_the_signals_speed_test_judges_fairly():
    from alankar.tools.bench_signals import KINDS, parse, report, same_work
    printed = "".join(f"{kind} 0.5\n" for kind in KINDS) + "630.12\n42\n0.5\n7\nCommon Cuckoo\n"
    times, facts = parse(printed)
    assert times == {kind: 0.5 for kind in KINDS} and facts == ["630.12", "42", "0.5", "7", "Common Cuckoo"]
    assert same_work(facts, ["630.12", "42", "0.50", "7", "Common Cuckoo"])  # (numbers compared as numbers)
    assert not same_work(facts, ["630.13", "42", "0.5", "7", "Common Cuckoo"])
    assert not same_work(facts, ["630.12", "42", "0.5", "7", "Music"])
    assert not same_work(["630.12", "0", "-1", "7", "x"], ["630.12", "0", "-1", "7", "x"])  # (no events: no test)
    assert not same_work(facts[:4], facts[:4])
    slower = {kind: 0.6 for kind in KINDS}
    said = report({"signals": (slower, facts), "signals_cpp": (times, facts)}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "Both found the same" in said
    said = report({"signals": (times, facts), "signals_cpp": (times, facts[:4] + ["Music"])}, 1)
    assert "PROBLEM" in said and "1.00 times as long" in said and "met)" in said


def test_the_signals_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "signals.alk")).problems


def test_the_robotics_speed_test_judges_fairly():
    from alankar.tools.bench_robotics import KINDS, parse, report, same_work
    printed = "".join(f"{kind} 0.5\n" for kind in KINDS) + "yes\n9.6\n-1.34\n0.13\n-1.33\n0.12\n-41.6\n0\n"
    times, facts = parse(printed)
    assert times == {kind: 0.5 for kind in KINDS} and facts == ["yes", "9.6", "-1.34", "0.13", "-1.33", "0.12",
                                                                 "-41.6", "0"]
    assert same_work(facts, ["yes", "9.60", "-1.34", "0.13", "-1.33", "0.12", "-41.6", "0"])  # (numbers as numbers)
    assert not same_work(facts, ["yes", "9.6", "-1.34", "0.13", "-1.33", "0.12", "-41.5", "0"])
    assert not same_work(["no", *facts[1:]], ["no", *facts[1:]])  # (the ball must be found)
    assert not same_work(facts[:4], facts[:4])
    slower = {kind: 0.6 for kind in KINDS}
    said = report({"robotics": (slower, facts), "robotics_cpp": (times, facts)}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "Both found the red ball" in said
    said = report({"robotics": (times, facts), "robotics_cpp": (times, facts[:6] + ["0", "0"])}, 1)
    assert "PROBLEM" in said and "1.00 times as long" in said and "met)" in said


def test_the_robotics_speed_test_program_has_no_mistakes():
    source = BENCH_DIR / "robotics.alk"
    assert not analyse(read_source(source), path=source).problems  # (its world is the file beside it)


def test_the_healthcare_speed_test_judges_fairly():
    from alankar.tools.bench_healthcare import KINDS, parse, report, same_work
    printed = ("Educational tool, not a medical device.\n" + "".join(f"{kind} 0.5\n" for kind in KINDS)
               + "1988\n451\n66.5\n1.4\nearly, an unusual shape and wide\n1987\n360\n120\n300\n123\n-17\n")
    times, facts = parse(printed)
    assert times == {kind: 0.5 for kind in KINDS}
    assert facts == ["1988", "451", "66.5", "1.4", "early, an unusual shape and wide", "1987", "360", "120", "300",
                     "123", "-17"]
    assert same_work(facts, ["1988", "451", "66.50", "1.400", "early, an unusual shape and wide", "1987", "360",
                             "120", "300.0", "123", "-17"])
    assert not same_work(facts, [*facts[:9], "124", "-17"])
    assert not same_work(facts, ["1989", *facts[1:]])
    assert not same_work(facts, [*facts[:4], "early", *facts[5:]])
    assert not same_work(["0", "0", "0", "-1", "none", "0", "0", "1", "1", "0", "0"],
                         ["0", "0", "0", "-1", "none", "0", "0", "1", "1", "0", "0"])
    assert not same_work(facts[:4], facts[:4])
    slower = {kind: 0.6 for kind in KINDS}
    said = report({"healthcare": (slower, facts), "healthcare_cpp": (times, facts)}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "Both found the same" in said
    said = report({"healthcare": (times, facts), "healthcare_cpp": (times, ["1989", *facts[1:]])}, 1)
    assert "PROBLEM" in said and "1.00 times as long" in said and "met)" in said


def test_the_healthcare_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "healthcare.alk")).problems


def test_the_vision_speed_test_judges_fairly():
    from alankar.tools.bench_vision import KINDS, parse, report, same_work
    printed = ("".join(f"{kind} 0.5\n" for kind in KINDS)
               + "960\n881\n637\n622\n7\n197\n567\n97\n134\n0.94\n3\ndog\n5\n0.876\nOPEN 24 HOURS\nTea and Coffee\n")
    times, facts = parse(printed)
    assert times == {kind: 0.5 for kind in KINDS}
    assert facts[11] == "dog" and facts[14:] == ["OPEN 24 HOURS", "Tea and Coffee"]
    assert same_work(facts, [*facts[:9], "0.940", *facts[10:]])
    assert not same_work(facts, [*facts[:4], "6", *facts[5:]])
    assert not same_work(facts, [*facts[:11], "cat", *facts[12:]])
    assert not same_work(facts, [*facts[:14], "OPEN 24 HOURS", "Tea and Toffee"])
    assert not same_work(facts, facts[:15])
    none = [*facts[:4], "0", *facts[5:]]
    assert not same_work(none, none)
    slower = {kind: 0.6 for kind in KINDS}
    said = report({"vision": (slower, facts), "vision_cpp": (times, facts), "same picture": True}, 1)
    assert "1.20 times as long" in said and "NOT met" in said and "Both found the same" in said
    assert '"OPEN 24 HOURS / Tea and Coffee"' in said
    said = report({"vision": (times, facts), "vision_cpp": (times, facts), "same picture": False}, 1)
    assert "PROBLEM" in said and "the edited pictures differ" in said


def test_the_vision_speed_test_program_has_no_mistakes():
    assert not analyse(read_source(BENCH_DIR / "vision.alk")).problems

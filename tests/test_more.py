"""Behaviour that needs more than an expected-output file (running programs, the test command)."""

import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build, check_source
from alankar.errors import AlankarError
from alankar.tools import cli


def run(source: str, tmp_path: Path, typed: str = "") -> subprocess.CompletedProcess:
    exe = build(source, tmp_path / "program.exe").exe
    return subprocess.run([str(exe)], input=typed.encode(), capture_output=True, timeout=30, cwd=tmp_path)


def test_whole_division_by_zero_stops_with_a_message(tmp_path):
    result = run("ask for n\nshow the whole part of 7 divided by n\n", tmp_path, "0\n")
    assert result.returncode == 1
    assert "I can't divide by zero" in result.stderr.decode()


def test_a_missing_key_nothing_handles_stops_with_a_message(tmp_path):
    result = run('prices is a table of "pen" to 15\nshow prices for "pencil"\n', tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == "Line 2: 'show prices for \"pencil\"'. There is no \"pencil\" in prices."


def test_a_slice_outside_the_list_stops_with_a_message(tmp_path):
    result = run("numbers is a list of 10, 20\nshow items 2 to 5 of numbers\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 2: 'show items 2 to 5 of numbers'. Items 2 to 5 aren't all in the list, which has 2 items.")


def test_the_square_root_of_a_negative_number_stops_with_a_message(tmp_path):
    result = run("ask for n\nshow the square root of n\n", tmp_path, "-4\n")
    assert result.returncode == 1
    assert "A negative number (-4) has no square root." in result.stderr.decode()


def test_json_from_alankar_is_valid_json(tmp_path):
    import json
    program = ('members is a list of "Asha", "Ravi"\n'
               'team is a group with name "Bl\u00e9u" and started 15 March 2024 and members members\n'
               'show team as JSON\n'
               'show ("tab" joined with a tab joined with "x" joined with a quote mark) as JSON\n')
    result = run(program, tmp_path)
    first, second = result.stdout.decode("utf-8").splitlines()
    assert json.loads(first)["members"] == ["Asha", "Ravi"]
    assert json.loads(second) == 'tab\tx"'


TESTED = (
    "to double a number:\n    give back number times 2\n\n"
    'prices is a table of "pen" to 15\n'
    "test that double 21 is 42\n"
    "test that double 2 is 5\n"
    'test that prices for "pencil" is 3\n'
    "test that 3 is in a list of 1, 2, 3\n"
)


def test_alankar_test_runs_the_tests_and_says_which_pass(tmp_path):
    exe = build(TESTED, tmp_path / "tested.exe", testing=True).exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.returncode == 1  # one or more failed
    assert result.stdout.decode().replace("\r\n", "\n") == (
        "passed: Line 5: test that double 21 is 42\n"
        "FAILED: Line 6: test that double 2 is 5 (double 2 is 4)\n"
        'FAILED: Line 7: test that prices for "pencil" is 3 (There is no "pencil" in prices.)\n'
        "passed: Line 8: test that 3 is in a list of 1, 2, 3\n"
        "4 tests: 2 passed, 2 failed.\n")


def test_all_tests_passing_exits_with_0(tmp_path):
    exe = build("test that 1 plus 1 is 2\n", tmp_path / "ok.exe", testing=True).exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.returncode == 0
    assert result.stdout.decode().strip().splitlines()[-1] == "1 test: 1 passed, 0 failed."


def test_the_test_command_exists_and_handles_programs_without_tests(tmp_path, capsys):
    program = tmp_path / "plain.alk"
    program.write_text('show "hi"\n', encoding="utf-8")
    assert cli.main(["test", str(program)]) == 0
    assert "has no 'test that' sentences" in capsys.readouterr().out


def warnings_for(source: str) -> list[str]:
    analysis = analyse(source)
    assert not analysis.problems, analysis.problems
    return [str(w) for w in analysis.warnings]


def test_steps_after_leaving_are_warned_about_once_per_group():
    assert warnings_for(
        "to check a number:\n"
        "    if number is more than 0:\n"
        "        give back \"positive\"\n"
        "    otherwise:\n"
        "        fail with \"too small\"\n"
        "    show \"never\"\n"
        "    show \"never either\"\n"
        "\n"
        "show check 5\n"
        "for each n from 1 to 3:\n"
        "    skip\n"
        "    show n\n") == [
        "Line 6: 'show \"never\"'. This step can never run, because every way through the if on line 2 leaves "
        "first. Remove it or move it above line 2.",
        "Line 12: 'show n'. This step can never run, because 'skip' on line 11 always leaves first. Remove it or "
        "move it above line 11."]


def test_a_forever_loop_without_stop_never_lets_the_next_step_run():
    assert warnings_for("repeat forever:\n    show 1\nshow 2\n") == [
        "Line 3: 'show 2'. This step can never run, because 'repeat forever' on line 1 never ends (nothing inside "
        "it says 'stop'). Remove it or move it above line 1."]
    assert warnings_for("repeat forever:\n    if yes:\n        stop\nshow 2\n") == []
    assert warnings_for("repeat forever:\n    for each n from 1 to 2:\n        stop\nshow 2\n") != []


def test_steps_that_may_run_are_not_warned_about():
    assert warnings_for("if yes:\n    show 1\notherwise:\n    show 2\nshow 3\n") == []
    assert warnings_for("depending on 3:\n    when it is 3:\n        show 1\nshow 2\n") == []


def test_warnings_are_shown_but_the_program_still_builds(tmp_path, capsys):
    program = tmp_path / "warned.alk"
    program.write_text("do this 1 times:\n    stop\n    show 1\nshow \"done\"\n", encoding="utf-8")
    assert cli.main(["check", str(program)]) == 0
    assert "Warning: Line 3: 'show 1'. This step can never run" in capsys.readouterr().err
    result = build(program.read_text(encoding="utf-8"), tmp_path / "warned.exe")
    assert len(result.warnings) == 1


def test_unpacking_items_needs_exactly_that_many(tmp_path):
    result = run("a and b are the items of a list of 1, 2, 3\nshow a\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == ("Line 1: 'a and b are the items of a list of 1, 2, 3'. There are 2 "
                                              "names, so the list must have exactly 2 items, but it has 3.")


def test_unpacking_parts_needs_an_item_for_each_name_but_the_last(tmp_path):
    result = run("a, b and rest are the parts of a list of 1\nshow a\n", tmp_path)
    assert result.returncode == 1
    assert "There is no item 2 to give 'b': the list has 1 items." in result.stderr.decode()


def test_taking_from_an_empty_list_stops_with_a_message(tmp_path):
    result = run("queue is an empty list\nadd 1 to the end of queue\nshow take the first item from queue\n"
                 "show take the first item from queue\n", tmp_path)
    assert result.returncode == 1
    assert result.stdout.decode().strip() == "1"
    assert result.stderr.decode().strip() == ("Line 4: 'show take the first item from queue'. There is nothing "
                                              "to take: 'queue' is empty.")


SHAPES = (
    "note: sentences about shapes, for other programs to use\n"
    "pi is always 3.14\n"
    "sides is always 4\n"
    "keep sides private to this file\n"
    "a shape is a circle with radius, or a square with side\n"
    "to square a number:\n"
    "    give back number times number\n"
    "\n"
    "to work out the area of a shape:\n"
    "    depending on shape:\n"
    "        when it is a circle:\n"
    "            give back pi times square shape's radius\n"
    "        when it is a square:\n"
    "            give back square shape's side\n"
    "\n"
    "to work out the outline of a plot:\n"
    "    give back count sides times plot's side\n"
    "\n"
    "to count sides:\n"
    "    give back sides\n"
    "\n"
    "keep count sides private to this file\n"
    "test that square 3 is 9\n"
)


def write_shapes(tmp_path: Path) -> None:
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "shapes.alk").write_text(SHAPES, encoding="utf-8")


def test_a_program_uses_the_sentences_of_another_file(tmp_path):
    write_shapes(tmp_path)
    program = tmp_path / "garden.alk"
    program.write_text(
        "use the sentences from lib/shapes.alk\n"
        "bed is a circle with radius 2\n"
        "show work out the area of bed\n"
        "show square 5\n"
        "show pi\n"
        "plot is a square with side 3\n"
        "show work out the outline of plot\n", encoding="utf-8")
    exe = build(program.read_text(encoding="utf-8"), tmp_path / "garden.exe", path=program).exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.stdout.decode().replace("\r\n", "\n") == "12.56\n25\n3.14\n12\n"


def mistakes(tmp_path: Path, source: str) -> list[str]:
    program = tmp_path / "main.alk"
    program.write_text(source, encoding="utf-8")
    return [str(p) for p in analyse(source, program).problems]


def test_what_a_file_keeps_private_cannot_be_used(tmp_path):
    write_shapes(tmp_path)
    assert mistakes(tmp_path, "use the sentences from lib/shapes.alk\nshow sides\n") == [
        "Line 2: 'show sides'. 'sides' is kept private to lib/shapes.alk, so it can't be used here. "
        "lib/shapes.alk says 'keep sides private to this file'. Give this program its own 'sides'."]
    assert mistakes(tmp_path, "use the sentences from lib/shapes.alk\nshow count sides\n") == [
        "Line 2: 'show count sides'. 'count sides' is kept private to lib/shapes.alk, so it can't be used "
        "here. lib/shapes.alk says 'keep count sides private to this file': only its own sentences use it. "
        "Use the sentences lib/shapes.alk doesn't keep private."]
    assert mistakes(tmp_path, "use the sentences from lib/shapes.alk\nsides is 6\nshow sides\n") == []


def test_mistakes_in_a_used_file_say_which_file(tmp_path):
    (tmp_path / "helpers.alk").write_text("to double a number:\n    give back numbr times 2\n\nshow 1\n",
                                          encoding="utf-8")
    found = mistakes(tmp_path, "use the sentences from helpers.alk\nshow double 2\n")
    assert any(m.startswith("helpers.alk, line 2: 'give back numbr times 2'. I don't know the name 'numbr'.")
               for m in found)
    assert any(m.startswith("helpers.alk, line 4: 'show 1'. A file that other programs use only teaches "
                            "sentences and fixes values") for m in found)


def test_a_missing_file_and_files_that_use_each_other(tmp_path):
    assert mistakes(tmp_path, "use the sentences from nowhere.alk\n")[0].startswith(
        "Line 1: 'use the sentences from nowhere.alk'. I can't find the file 'nowhere.alk'.")
    (tmp_path / "a.alk").write_text("use the sentences from main.alk\n", encoding="utf-8")
    assert any("'main.alk' uses this file, so this file can't use it back." in m
               for m in mistakes(tmp_path, "use the sentences from a.alk\n"))


def test_a_stop_inside_a_used_sentence_says_which_file(tmp_path):
    (tmp_path / "helpers.alk").write_text("to first of a list:\n    give back item 1 of list\n", encoding="utf-8")
    program = tmp_path / "main.alk"
    program.write_text("use the sentences from helpers.alk\nnumbers is an empty list\nadd 1 to the end of numbers\n"
                       "remove 1 from numbers\nshow first of numbers\n", encoding="utf-8")
    exe = build(program.read_text(encoding="utf-8"), tmp_path / "main.exe", path=program).exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.returncode == 1
    assert result.stderr.decode().startswith("helpers.alk, line 2: 'give back item 1 of list'. There is no item 1")


def test_the_run_command_finds_used_files_next_to_the_program(tmp_path, capsys):
    write_shapes(tmp_path)
    program = tmp_path / "garden.alk"
    program.write_text("use the sentences from lib/shapes.alk\nshow square 4\n", encoding="utf-8")
    assert cli.main(["check", str(program)]) == 0


def test_shifting_too_far_stops_with_a_message(tmp_path):
    result = run("ask for n\nshow 1 shifted left by the whole part of n\n", tmp_path, "70\n")
    assert result.returncode == 1
    assert "Bits can only be shifted by 0 to 63 places, not 70." in result.stderr.decode()


def test_the_program_hands_back_its_code(tmp_path):
    result = run('show "stopping"\nstop the program with code 3\nshow "never"\n', tmp_path)
    assert result.returncode == 3
    assert result.stdout.decode().strip() == "stopping"


def test_a_step_after_stopping_the_program_is_warned_about():
    [warning] = analyse("stop the program\nshow 1\n").warnings
    assert "because 'stop the program' on line 1 always ends it first" in str(warning)


def test_settings_come_from_the_environment(tmp_path):
    import os
    exe = build('show the setting ALANKAR_GREETING from the environment, or "none" if nothing\n',
                tmp_path / "setting.exe").exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30,
                            env={**os.environ, "ALANKAR_GREETING": "Namaste"})
    assert result.stdout.decode().strip() == "Namaste"


def test_the_words_typed_after_the_programs_name(tmp_path):
    exe = build("for each word in the words typed after the program's name:\n    show \"Hello, \" joined with word\n",
                tmp_path / "greet.exe").exe
    result = subprocess.run([str(exe), "Asha", "Ravi Kumar", "नमस्ते"],
                            capture_output=True, timeout=30)
    assert result.stdout.decode("utf-8").replace("\r\n", "\n") == (
        "Hello, Asha\nHello, Ravi Kumar\nHello, नमस्ते\n")


def test_alankar_run_passes_the_words_on(tmp_path, capfd):
    program = tmp_path / "count.alk"
    program.write_text("show the length of the words typed after the program's name\n", encoding="utf-8")
    assert cli.main(["run", str(program), "a", "b", "--c"]) == 0
    assert capfd.readouterr().out.strip() == "3"


def test_a_byte_must_be_from_0_to_255(tmp_path):
    result = run("data is a list of 104, 300\nshow the text from the bytes data\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == ("Line 2: 'show the text from the bytes data'. A byte is a whole number "
                                              "from 0 to 255, not 300.")


OVERFLOW_FIX = (" For a bigger answer, make one of the numbers huge (for example 'x as a huge number'), or write it "
                "as a decimal for an approximate one.")


def test_overflow_always_stops_both_ways(tmp_path):
    source = "ask for n as a whole number\nshow n times 4611686018427387904\n"
    result = run(source, tmp_path, "-3\n")
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 2: 'show n times 4611686018427387904'. The answer is too small for a whole number. Whole numbers "
        "can go down to -9223372036854775808." + OVERFLOW_FIX)
    result = run(source, tmp_path, "3\n")
    assert result.returncode == 1
    assert "The answer is too big for a whole number. Whole numbers can go up to 9223372036854775807." in (
        result.stderr.decode())
    assert run("use strict mode\n" + source, tmp_path, "3\n").returncode == 1


@pytest.mark.parametrize("step", ["add 1 to x", "show x plus 1", "show x times 2", "show minus y",
                                  "show y minus 1", "show the whole part of y divided by m",
                                  "show the absolute value of y", "show the sum of a list of x, 1"])
def test_every_kind_of_whole_number_maths_stops_past_the_ends(step, tmp_path):
    source = ("ask for x as a whole number\nask for y as a whole number\nask for m as a whole number\n"
              + step + "\nshow \"after\"\n")
    result = run(source, tmp_path, "9223372036854775807\n-9223372036854775808\n-1\n")
    assert result.returncode == 1, result.stdout
    assert "after" not in result.stdout.decode()
    assert f"Line 4: '{step}'. The answer is too" in result.stderr.decode()


def test_use_wrapping_maths_lets_whole_numbers_wrap_round(tmp_path):
    result = run("use wrapping maths\nask for n as a whole number\nshow n times 4611686018427387904\n"
                 "add 1 to n\nshow n\n", tmp_path, "3\n")
    assert result.returncode == 0  # as in C, Java and Rust's release builds
    assert result.stdout.decode().replace("\r\n", "\n") == "n? -4611686018427387904\n4\n"


def test_strict_mode_and_wrapping_maths_dont_go_together():
    [problem] = analyse("use strict mode\nuse wrapping maths\nshow 1\n").problems
    assert problem.what == "A program can't use both strict mode and wrapping maths."
    with pytest.raises(AlankarError, match="written at the left edge"):
        check_source("if 1 is 1:\n    use wrapping maths\n")


def test_without_strict_mode_warnings_dont_stop_the_build():
    analysis = analyse("do this 2 times:\n    stop\n    show 1\n")
    assert not analysis.problems and len(analysis.warnings) == 1


def test_measuring_without_a_name_shows_the_time(tmp_path):
    import re
    result = run('measure how long this takes:\n    show "work"\n', tmp_path)
    lines = result.stdout.decode().splitlines()
    assert lines[0] == "work"
    assert re.fullmatch(r"That took \d+\.\d{3} seconds\.", lines[1])


def test_a_missing_folder_stops_the_program_unless_tried(tmp_path):
    result = run('show the folder "nowhere"\n', tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == "Line 1: 'show the folder \"nowhere\"'. There is no folder 'nowhere'."


def test_a_program_that_fails_stops_this_one_unless_tried(tmp_path):
    result = run('run the program "exit 4"\nshow "never"\n', tmp_path)  # (cmd on Windows, sh on Linux)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == ("Line 1: 'run the program \"exit 4\"'. The program 'exit 4' finished "
                                              "with code 4.")


def test_keeping_a_record_of_what_happens(tmp_path):
    import re
    result = run('keep a record of what happens in the file app.log\nrecord "Order sent"\ntotal is 5\nrecord total\n'
                 'show "done"\nfail with "Out of stock"\n', tmp_path)
    assert result.stdout.decode().strip() == "done"
    lines = (tmp_path / "app.log").read_text(encoding="utf-8").splitlines()
    stamp = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  "
    assert [re.sub(stamp, "", line) for line in lines] == [
        "The program started.", "Order sent", "5", "Line 6: 'fail with \"Out of stock\"'. Out of stock"]
    assert all(re.match(stamp, line) for line in lines)


def test_the_record_is_kept_in_log_txt_by_default(tmp_path):
    run("keep a record of what happens\nshow item 3 of a list of 1\n", tmp_path)
    lines = (tmp_path / "log.txt").read_text(encoding="utf-8").splitlines()
    assert lines[-1].endswith("Line 2: 'show item 3 of a list of 1'. There is no item 3: the list has 1 items. "
                              "Check the length first, with 'the length of'.")


def _local_server():
    """A tiny web server on this computer: / answers with a greeting, anything else with 404."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self):
            body = "Hello from the server\nSecond line".encode() if self.path == "/" else b"missing"
            self.send_response(200 if self.path == "/" else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.mark.windows_only("internet")
def test_getting_a_page(tmp_path):
    server = _local_server()
    address = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        result = run(f'get the page at "{address}/"\n'
                     'show split page by lines\n'
                     f'get the page at "{address}/missing" and call it other\n', tmp_path)
    finally:
        server.shutdown()
    assert result.stdout.decode().strip() == "Hello from the server, Second line"
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        f"Line 3: 'get the page at \"{address}/missing\" and call it other'. The page at '{address}/missing' "
        f"answered with code 404.")


@pytest.mark.windows_only("internet")
def test_no_answer_is_a_failure(tmp_path):
    result = run('try to get the page at "http://127.0.0.1:1/"; if that fails:\n    show "no answer"\n', tmp_path)
    assert result.stdout.decode().strip() == "no answer"


def test_patterns_match_like_pythons_regular_expressions():
    import re
    from alankar.checker.patterns import compile_pattern

    def fits(dfa, text):
        state = 0
        for byte in text.encode():
            state = dfa.next[state * 256 + byte]
            if state < 0:
                return False
        return dfa.accepting[state]

    cases = {r"[a-z]+@[a-z]+\.com": ["a@b.com", "A@b.com", "a@b.co"], r"(ab|cd)*e?": ["", "abcde", "abc"],
             r"\d{2,4}": ["1", "12", "12345"], r"[^a-c]x": ["dx", "ax", "éx"], r"colou?r": ["color", "colouur"],
             r"^\w+\s\w+$": ["hello world", "hello  world"], "[α-ω]+": ["αβ", "ab"]}
    for pattern, texts in cases.items():
        dfa = compile_pattern(pattern, True)
        for text in texts:
            assert fits(dfa, text) == (re.fullmatch(pattern, text, re.ASCII) is not None), (pattern, text)


def test_multiplying_matrices_of_sizes_that_dont_fit_stops(tmp_path):
    result = run("a is a matrix of (1, 2), (3, 4)\nb is a matrix of (1, 2, 3)\nshow a times b\n", tmp_path)
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 3: 'show a times b'. To multiply two matrices, the first must have as many columns as the second has "
        "rows (2 and 1 here).")


def test_exact_decimals_with_too_many_digits_stop(tmp_path):
    result = run("use exact decimals\nask for n\nshow n times 1000000000000000.5\n", tmp_path, "123456\n")
    assert result.returncode == 1
    assert "This number has too many digits for an exact decimal" in result.stderr.decode()


def test_huge_numbers_agree_with_python(tmp_path):
    import random
    random.seed(7)
    numbers = [random.randint(-10 ** 40, 10 ** 40) for _ in range(6)]
    lines, expected = [], []
    for a, b in zip(numbers, numbers[1:]):
        divisor = random.randint(1, 10 ** 12) * random.choice([1, -1])
        written = f"minus {-divisor}" if divisor < 0 else str(divisor)
        lines +=[f"a is {abs(a)} as a huge number", f"b is {abs(b)} as a huge number"]
        lines += ["a is minus a" if a < 0 else "note: positive", "b is minus b" if b < 0 else "note: positive"]
        lines += ["show a plus b", "show a minus b", "show a times b", f"show the whole part of a divided by {written}",
                  f"show the remainder of a divided by {written}", "show a is less than b"]
        quotient = abs(a) // abs(divisor) * (1 if (a >= 0) == (divisor > 0) else -1)
        expected += [a + b, a - b, a * b, quotient, a - quotient * divisor, "yes" if a < b else "no"]
    result = run("\n".join(lines) + "\n", tmp_path)
    assert result.stdout.decode().split() == [str(x) for x in expected]


def test_programs_built_side_by_side_keep_their_own_decimals(tmp_path):
    """Exact and ordinary decimals, built at the same time on several threads: each program is made its own way
    (the backend's mode is per thread: a shared one mixed them up)."""
    from concurrent.futures import ThreadPoolExecutor
    exact, ordinary = "use exact decimals\nshow 0.1 plus 0.2 is 0.3\n", "show 0.1 plus 0.2 is 0.3\n"
    jobs = [(i, exact if i % 2 else ordinary) for i in range(24)]
    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(lambda job: build(job[1], tmp_path / f"p{job[0]}.exe").exe, jobs))
    for (i, _), exe in zip(jobs, made):
        shown = subprocess.run([str(exe)], capture_output=True, timeout=30).stdout.decode().strip()
        assert shown == ("yes" if i % 2 else "no"), f"program {i}"

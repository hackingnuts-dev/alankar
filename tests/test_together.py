"""Doing several things at once: generators ('give each'), threads, 'start ..., and meanwhile', channels and
parallel work over lists."""

import pytest

from test_more import run

COUNT_UP_TO = """to count up to a limit:
    count is 1
    while count is at most limit:
        show "making " joined with count
        give each count
        add 1 to count

"""


def test_a_generator_makes_each_answer_only_when_it_is_asked_for(tmp_path):
    result = run(COUNT_UP_TO + "for each number in count up to 3:\n    show number\n", tmp_path)
    assert result.stdout.decode().split() == ["making", "1", "1", "making", "2", "2", "making", "3", "3"]


def test_a_generator_used_as_a_value_is_a_list_of_its_answers(tmp_path):
    result = run(COUNT_UP_TO + "numbers is count up to 2\nshow numbers\nshow the length of numbers\n", tmp_path)
    assert result.stdout.decode().splitlines() == ["making 1", "making 2", "1, 2", "2"]


def test_a_generator_can_go_on_forever_when_the_loop_stops_early(tmp_path):
    source = ("to every square:\n    n is 1\n    repeat forever:\n        give each n times n\n        add 1 to n\n\n"
              "for each s in every square:\n    if s is more than 50:\n        stop\n    show s\n")
    assert run(source, tmp_path).stdout.decode().split() == ["1", "4", "9", "16", "25", "36", "49"]


def test_a_generator_that_fails_fails_where_it_is_used(tmp_path):
    source = ('to halves of a number:\n    give each number divided by 2\n    fail with "no more halves"\n\n'
              'try to show halves of 3; if that fails:\n    show "it failed"\n'
              'for each h in halves of 5:\n    show h\n')
    result = run(source, tmp_path)
    assert result.stdout.decode().split() == ["it", "failed", "2.5"]
    assert result.returncode == 1
    assert result.stderr.decode().strip() == "Line 7: 'for each h in halves of 5:'. no more halves"


def test_generators_work_with_text_and_inside_each_other(tmp_path):
    source = ('to letters of a word:\n    for each letter in split word by spaces:\n'
              '        give each letter\n\n'
              'to shouted letters of a word:\n    for each letter in letters of word:\n'
              '        give each letter in capitals\n\n'
              'for each letter in shouted letters of "a b c":\n    show letter\n')
    assert run(source, tmp_path).stdout.decode().split() == ["A", "B", "C"]


def test_steps_done_at_the_same_time_all_finish_before_the_program_carries_on(tmp_path):
    source = ("to slow double a number:\n    wait 0.3 seconds\n    give back number times 2\n\n"
              "total is 0\nmeasure how long this takes and call it seconds:\n"
              "    do these at the same time:\n        a is slow double 1\n        b is slow double 2\n"
              "        c is slow double 3\n        repeat 3 times:\n            add 1 to total\n"
              "show a plus b plus c plus total\nshow seconds is less than 0.6\n")
    assert run(source, tmp_path).stdout.decode().split() == ["15", "yes"]


def test_each_step_at_the_same_time_has_its_own_failures(tmp_path):
    source = ('do these at the same time:\n'
              '    try to read the file missing.txt; if that fails:\n        show "no file"\n'
              '    show "fine"\n'
              'do these at the same time:\n    n is the number in "x"\n')
    result = run(source, tmp_path)
    assert sorted(result.stdout.decode().split()) == ["file", "fine", "no"]
    assert result.returncode == 1
    assert result.stderr.decode().strip() == "Line 6: 'n is the number in \"x\"'. \"x\" isn't a number."


def test_steps_at_the_same_time_inside_a_taught_sentence(tmp_path):
    source = ("limit is always 3\nto both halves of a number:\n    do these at the same time:\n"
              "        first is number divided by 2\n        second is limit plus 1\n"
              "    give back first plus second\n\nshow both halves of 4\n")
    assert run(source, tmp_path).stdout.decode().strip() == "6"


def test_start_and_meanwhile_waits_for_the_sentence_after_the_steps(tmp_path):
    source = ('start waiting 0.3 seconds, and meanwhile:\n    show "working"\nshow "done"\n'
              'to slow answer:\n    wait 0.2 seconds\n    give back 42\n\n'
              'start setting answer to slow answer, and meanwhile:\n    show "asking"\nshow answer\n')
    assert run(source, tmp_path).stdout.decode().split() == ["working", "done", "asking", "42"]


@pytest.mark.windows_only("internet")
def test_a_failure_while_meanwhile_steps_run_still_waits_and_stops(tmp_path):
    source = ('start getting the page at "http://127.0.0.1:1/", and meanwhile:\n    show "asked"\n')
    result = run(source, tmp_path)
    assert result.stdout.decode().strip() == "asked"
    assert result.returncode == 1
    assert "there was no answer" in result.stderr.decode()


def test_steps_at_the_same_time_pass_values_through_a_channel(tmp_path):
    source = ("to slow square a number:\n    wait 0.1 seconds\n    give back number times number\n\n"
              "results is a channel\ndo these at the same time:\n    send slow square 2 to results\n"
              "    send slow square 3 to the results channel\n    send 1 to results\n"
              "total is 0\nfor each message in results:\n    add message to total\nshow total\n")
    assert run(source, tmp_path).stdout.decode().strip() == "14"


def test_a_channel_is_shared_with_a_sentence_and_read_while_it_sends(tmp_path):
    source = ("to fill a box:\n    for each n from 1 to 3:\n        wait 0.05 seconds\n        send n times 10 to box\n\n"
              'box is a channel\nstart filling box, and meanwhile:\n    for each message in box:\n        show message\n'
              'show "done"\nshow the kind of box\n')
    assert run(source, tmp_path).stdout.decode().splitlines() == ["10", "20", "30", "done", "channel of whole numbers"]


def test_waiting_on_a_channel_nothing_can_send_to_fails(tmp_path):
    source = ('words is a channel\nsend "hello" to words\nshow the next message from words\n'
              'try to show the next message from words; if that fails:\n    show "nothing more"\n'
              'show the next message from words\n')
    result = run(source, tmp_path)
    assert result.stdout.decode().split() == ["hello", "nothing", "more"]
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 6: 'show the next message from words'. Nothing more can arrive on 'words': it is empty, and nothing "
        "else is running that could send to it.")


def test_apply_at_the_same_time_shares_the_items_out_and_keeps_their_order(tmp_path):
    source = ("to slow double a number:\n    wait 0.2 seconds\n    give back number times 2\n\n"
              "numbers is a list of 1, 2, 3, 4, 5, 6, 7, 8\n"
              "measure how long this takes and call it seconds:\n"
              "    doubled is apply slow double to each n in numbers at the same time\n"
              "show doubled\nshow seconds is less than 1.2\n"
              "show apply slow double to each n in an empty list at the same time\n")
    assert run(source, tmp_path).stdout.decode().splitlines() == ["2, 4, 6, 8, 10, 12, 14, 16", "yes", "an empty list"]


def test_for_each_at_the_same_time_with_skip_and_a_channel(tmp_path):
    source = ("numbers is a list of 1, 2, 3, 4, 5, 6, 7, 8\nresults is a channel\n"
              "for each n in numbers, at the same time:\n    if n is 3:\n        skip\n"
              "    square is n times n\n    send square to results\n"
              "total is 0\nfor each message in results:\n    add message to total\nshow total\n")
    assert run(source, tmp_path).stdout.decode().strip() == "195"


def test_the_sum_and_average_of_a_list(tmp_path):
    source = ('scores is a list of 70, 80, 90\nshow the average of scores\nshow the sum of scores\n'
              'show the sum of 2 and 3\nshow the average of a list of 1.5, 2\n'
              'empty is an empty list\nadd 1 to the end of empty\nremove 1 from empty\n'
              'try to show the average of empty; if that fails:\n    show "no average"\n')
    assert run(source, tmp_path).stdout.decode().splitlines() == ["80", "240", "5", "1.75", "no average"]

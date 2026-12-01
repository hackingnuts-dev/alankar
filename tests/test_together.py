"""Doing several things at once: generators ('give each'), threads, 'start ..., and meanwhile', channels and
parallel work over lists."""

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

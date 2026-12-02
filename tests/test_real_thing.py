"""A taught sentence works on the real thing it is given (as 'for each' works on the list's own items): 'jump
player' changes the player. 'a copy of player' gives it a value of its own instead. The same thing can't be given
twice in one use, and a sentence that changes what it is given can't be given a fixed value or a frozen name."""

import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.errors import AlankarError

def run(source: str, tmp_path: Path) -> str:
    exe = build(source, tmp_path / "program.exe").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=30, cwd=tmp_path)
    assert done.returncode == 0, done.stderr.decode()
    return done.stdout.decode().replace("\r\n", "\n")


def problem(source: str) -> str:
    found = analyse(source).problems
    assert found, "expected a mistake"
    return str(found[0])


PET = "a pet is a dog with name, or a cat with name and lives\n"


# --- the real thing -----------------------------------------------------------------------------------------------

def test_changing_a_field_changes_the_real_record(tmp_path):
    assert run(PET + 'to rename a dog:\n    change dog\'s name to "Rex"\nmax is a dog with name "Max"\nrename max\n'
                     "show max's name\n", tmp_path) == "Rex\n"


def test_a_new_value_goes_back_into_the_name(tmp_path):
    assert run("to double a number:\n    change number to number times 2\nn is 5\ndouble n\nshow n\n"
               'to shout a text:\n    change text to text joined with "!"\nword is "hi"\nshout word\nshow word\n',
               tmp_path) == "10\nhi!\n"


def test_adding_to_a_list_changes_the_real_list(tmp_path):
    assert run("to grow a list:\n    add 1 to the end of list\nscores is a list of 5\ngrow scores\ngrow scores\n"
               "show scores\n", tmp_path) == "5, 1, 1\n"


def test_giving_a_list_a_new_value_replaces_it(tmp_path):
    assert run("to empty a list:\n    change list to a list of 0\nscores is a list of 5, 6\nempty scores\n"
               "show scores\n", tmp_path) == "0\n"


def test_for_each_items_fields_and_items_of_lists(tmp_path):
    source = (PET + "to double a number:\n    change number to number times 2\n"
              "numbers is a list of 1, 2, 3\nfor each k in numbers:\n    double k\nshow numbers\n"
              "double item 2 of numbers\nshow numbers\n"
              'max is a dog with name "Max"\nto shout a text:\n    change text to text joined with "!"\n'
              "shout max's name\nshow max's name\n"
              'dogs is a list of a dog with name "A", a dog with name "B"\nshout item 2 of dogs\'s name\n'
              "show item 2 of dogs's name\n")
    assert run(source, tmp_path) == "2, 4, 6\n2, 8, 6\nMax!\nB!\n"


def test_named_values_are_the_real_things_too(tmp_path):
    assert run("to move a number with by 1:\n    change number to number plus by\n    change by to 0\n"
               "x is 1\nstep is 5\nmove x with by step\nshow x\nshow step\n", tmp_path) == "6\n0\n"


def test_a_sentence_handing_its_input_on_changes_the_real_thing(tmp_path):
    assert run("to bump a number:\n    add 1 to number\nto raise a number:\n    bump number\n    bump number\n"
               "n is 0\nraise n\nshow n\n"
               "to count down a number:\n    if number is more than 0:\n        change number to number minus 1\n"
               "        count down number\nm is 5\ncount down m\nshow m\n", tmp_path) == "2\n0\n"


def test_each_kind_of_a_variant_works_on_the_real_thing(tmp_path):
    source = (PET + 'to rename a dog:\n    change dog\'s name to "Rex"\nto rename a cat:\n    change cat\'s lives to 9\n'
              'to swap a dog:\n    change dog to a dog with name "New"\n'
              'to swap a cat:\n    change cat to a cat with name "Kit" and lives 3\n'
              'pets is a list of a dog with name "a", a cat with name "b" and lives 1\n'
              "for each pet in pets:\n    rename pet\nshow pets\nfor each pet in pets:\n    swap pet\nshow pets\n")
    assert run(source, tmp_path) == ("a dog with name Rex\na cat with name b and lives 9\n"
                                     "a dog with name New\na cat with name Kit and lives 3\n")


def test_values_made_there_and_then_are_fine_to_change(tmp_path):
    assert run("to double a number:\n    change number to number times 2\n    show number\nx is 4\ndouble 5\n"
               "double x plus 1\nshow x\n", tmp_path) == "10\n10\n4\n"


# --- copies ---------------------------------------------------------------------------------------------------------

def test_a_copy_is_a_value_of_its_own(tmp_path):
    source = (PET + 'to rename a dog:\n    change dog\'s name to "Rex"\nmax is a dog with name "Max"\n'
              "rename a copy of max\nshow max's name\nother is a copy of max\nrename other\nshow max's name\n"
              "show other's name\nscores is a list of 1, 2\nmore is a copy of scores\nadd 3 to the end of more\n"
              "show scores\nshow a copy of 5\n")
    assert run(source, tmp_path) == "Max\nMax\nRex\n1, 2\n5\n"


def test_giving_back_the_real_thing_gives_back_a_copy(tmp_path):
    assert run("to echo a list:\n    give back list\na is a list of 1, 2\nb is echo a\nadd 3 to the end of b\n"
               "show a\nshow b\n", tmp_path) == "1, 2\n1, 2, 3\n"


def test_a_sentence_that_changes_nothing_still_sees_the_real_thing(tmp_path):
    assert run("to total a list:\n    sum is 0\n    for each n in list:\n        add n to sum\n    give back sum\n"
               "scores is a list of 1, 2, 3\nshow total scores\nfreeze scores\nshow total scores\n",
               tmp_path) == "6\n6\n"


# --- what is refused ------------------------------------------------------------------------------------------------

def test_a_fixed_value_cant_be_given_to_a_sentence_that_changes_it():
    said = problem("to double a number:\n    change number to number times 2\ndays is always 7\ndouble days\n")
    assert said == ("Line 4: 'double days'. 'double' changes the value it is given, so it can't be given 'days': line "
                    "3 ('days is always 7') fixes the value of 'days'. A taught sentence works on the real thing it "
                    "is given, and a name given a value with 'is always' keeps it for the whole program. Give it a "
                    "copy to change instead: 'a copy of days'.")
    assert not analyse("to double a number:\n    change number to number times 2\ndays is always 7\n"
                       "double a copy of days\n").problems


def test_a_frozen_list_cant_be_given_to_a_sentence_that_changes_it():
    grow = "to grow a list:\n    add 1 to the end of list\n"
    said = problem(grow + "scores is a list of 1, 2\nfreeze scores\ngrow scores\n")
    assert said.startswith("Line 5: 'grow scores'. 'grow' changes the value it is given, so it can't be given "
                           "'scores': line 4 ('freeze scores') froze 'scores'.")
    assert "'a copy of scores'" in said
    lists = "to grow a list:\n    add 1 to the end of list\nall is a list of a list of 1\nfreeze all\n"
    assert "froze 'all'" in problem(lists + "grow item 1 of all\n")
    assert "line 4 ('freeze all') froze 'one'" in problem(lists + "for each one in all:\n    grow one\n")


def test_a_frozen_sprite_cant_be_changed_by_a_game_operation():
    said = problem('create a game window showing "T", 100 by 100\ns is a sprite 10 by 10 in red at 0, 0\n'
                   "freeze s\nhide s\n")
    assert "'s' can't be changed: line 3 ('freeze s') froze it." in said


def test_the_same_thing_cant_be_given_twice():
    combine = "to combine a number with extra 0:\n    show number plus extra\n"
    said = problem(combine + "x is 3\ncombine x with extra x\n")
    assert said == ("Line 4: 'combine x with extra x'. 'x' is given to 'combine' twice: as its value and as its "
                    "'extra'. A taught sentence works on the real thing it is given, so both would be one and the "
                    "same thing, and changing one would change the other. Give it a copy for one of them: "
                    "'a copy of x'.")
    assert not analyse(combine + "x is 3\ncombine x with extra a copy of x\ncombine x with extra 4\n").problems
    fields = PET + "to compare a dog with other \"\":\n    show other\nmax is a dog with name \"Max\"\n"
    assert "given to 'compare' twice" in problem(fields + "compare max with other max's name\n")
    lists = "to pair a number with other 0:\n    show number plus other\nall is a list of 1, 2\n"
    assert not analyse(lists + "pair item 1 of all with other item 2 of all\n").problems
    assert "given to 'pair' twice" in problem(lists + "pair item 1 of all with other item 1 of all\n")


def test_a_new_value_needs_somewhere_to_go():
    said = problem('to swap a text:\n    change text to "b"\nname is "abc"\nswap item 1 of name\n')
    assert "'swap' changes the value it is given, giving it a new value, and 'item 1 of name' can't be given one" \
        in said
    table = 'to double a number:\n    change number to number times 2\nnames is a table of 1 to "one"\n'
    assert "not an item of a list" in problem(table + "for each key in names:\n    double key\n")


def test_a_name_borrowed_from_the_sentence_around_cant_be_changed():
    said = problem("to grow a list:\n    add 1 to the end of list\nto outer a number:\n    things is a list of number\n"
                   "    to bump a value:\n        grow things\n    bump 1\n    show things\nouter 3\n")
    assert "'grow' changes the value it is given, so it can't be given 'things': 'things' belongs to 'outer'" in said


def test_a_sentence_that_gives_each_cant_change_what_it_is_given():
    said = problem("to count up to a number:\n    change number to 3\n    give each number\n"
                   "for each n in count up to 5:\n    show n\n")
    assert said.startswith("Line 1: 'to count up to a number:'. 'count up to' gives each of its answers in turn, "
                           "so it can't change 'number', which it is given.")


def test_a_sentence_cant_leave_what_it_is_given_with_nothing():
    said = problem(PET + "to forget a dog:\n    change dog to nothing\nmax is a dog with name \"Max\"\nforget max\n")
    assert "'forget' can leave 'dog' with nothing, so it can't change it." in said


def test_steps_at_the_same_time_cant_share_what_a_sentence_changes():
    grow = "to grow a list:\n    add 1 to the end of list\nscores is a list of 1\n"
    assert "'scores' is changed on line 5" in problem(grow + "do these at the same time:\n    grow scores\n"
                                                             "    show scores\n")
    assert "'scores' is changed on line 4" in problem(grow + "start grow scores, and meanwhile:\n    show scores\n")
    assert not analyse(grow + "start grow a copy of scores, and meanwhile:\n    show scores\n").problems


def test_what_a_variant_is_known_to_be_survives_changes_inside_it(tmp_path):
    source = (PET + 'to rename a dog:\n    change dog\'s name to "Rex"\n'
              'pet is a cat with name "Tom" and lives 9\npets is a list of pet, a dog with name "Max"\n'
              "for each one in pets:\n    if one is a dog:\n        rename one\n        show one's name\n")
    assert run(source, tmp_path) == "Rex\n"


def test_a_board_sentence_is_given_the_real_number(tmp_path):
    from alankar.backend.arduino import build_for_arduino
    source = "to bump a number:\n    add 1 to number\ntimes is 0\nbump times\nshow times\n"
    program = tmp_path / "board.alk"
    program.write_text(source, encoding="utf-8")
    sketch = build_for_arduino(source, program, compile_it=False).sketch.read_text(encoding="utf-8")
    assert "long long& v_number" in sketch and "(v_times);" in sketch

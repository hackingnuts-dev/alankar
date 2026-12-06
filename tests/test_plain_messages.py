"""Messages that say exactly what to write instead: comparing with symbols, 'a' or 'an' before a kind's name,
a name called item, and maths with text that holds a number."""

import pytest

from alankar.compiler import check_source
from alankar.errors import AlankarError
from alankar.checker.checker import an


def mistake(source: str) -> AlankarError:
    with pytest.raises(AlankarError) as caught:
        check_source(source)
    return caught.value


@pytest.mark.parametrize("written, words", [
    (">", "is more than"), ("<", "is less than"), (">=", "is at least"), ("<=", "is at most"), ("==", "is"),
    ("!=", "is not"), ("=", "is"), ("≥", "is at least"), ("≤", "is at most"), ("≠", "is not")])
def test_comparing_with_a_symbol_says_the_words_to_write(written, words):
    error = mistake(f"age is 20\nif age {written} 18:\n    show \"grown up\"\n")
    assert f"Alankar compares in words, not with '{written}'" in str(error)
    assert f"Write '{words}' instead of '{written}'" in str(error)
    assert error.fixes[0].replacement == words
    line = f"if age {written} 18:"
    start, end = error.span
    assert line[:start] + error.fixes[0].replacement + line[end:] == f"if age {words} 18:"


def test_a_symbol_against_a_word_gets_spaces_round_it():
    error = mistake("age is 20\nif age>18:\n    show \"grown up\"\n")
    line = "if age>18:"
    start, end = error.span
    assert line[:start] + error.fixes[0].replacement + line[end:] == "if age is more than 18:"


def test_a_symbol_inside_quotes_is_only_text():
    check_source('show "3 > 2, and 1 <= 1"\n')


@pytest.mark.parametrize("word, made", [("expense", "an expense"), ("apple", "an apple"), ("book", "a book"),
                                        ("unit", "a unit"), ("user", "a user"), ("hour", "an hour"),
                                        ("umbrella", "an umbrella"), ("one-off", "a one-off")])
def test_a_or_an_goes_by_the_sound(word, made):
    assert an(word) == made


def test_a_kind_starting_with_a_vowel_is_an_one():
    said = str(mistake('expense is an expense with what "tea" and amount 20\nshow expense\'s price\n'))
    assert "An expense has no 'price'. An expense has what and amount." in said
    assert "A expense" not in said


def test_a_control_can_be_called_item():
    check_source('create a window called Shop, 300 by 200\nadd a text box called item\n'
                 'add a button called buy showing "Buy"\nwhen buy is clicked:\n    show item\'s text\n')


def test_a_name_called_item_still_leaves_item_of_a_list():
    check_source('item is a person with name "Asha"\nshow item\'s name\nnames is a list of "a", "b"\n'
                 'show item 2 of names\n')


def test_maths_with_text_that_holds_a_number_says_the_number_in():
    error = mistake("write 41 to the file score.txt\nread the file score.txt and call it saved\nshow saved plus 1\n")
    assert "turn it into a number with 'the number in saved'" in str(error)
    assert "joined with" in str(error)  # (plus may also have meant joining text)
    assert error.fixes[0].replacement == "the number in saved"


def test_maths_with_a_sentence_s_input_given_text_says_where_to_fix_it():
    said = str(mistake('to double a number:\n    give back number times 2\n\nshow double "five"\n'))
    assert "where it is used, it is given text. Give it a number there." in said
    assert "the number in" not in said


def test_maths_with_a_number_in_quotes_still_says_remove_the_quotes():
    error = mistake('show "5" times 2\n')
    assert error.fixes[0].replacement == "5"

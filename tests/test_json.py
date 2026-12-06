"""Reading JSON (alankar/bridges/json_reading): 'the JSON in text', reading inside a JSON value, turning it into
Alankar's own values, and the messages for JSON with a mistake in it, a field that isn't there, or a value that
isn't the kind asked for."""

import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

PERSON = ('{"name": "Asha", "age": 20, "marks": [88, 92.5, 71], "member": true, "home": null, "city": "पुणे", '
          '"prices": {"pen": 15, "book": 120}, "grid": [[1, 2], [3, 4]]}')


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, folder: Path, files: dict | None = None, ok=True) -> list[str]:
    for name, text in (files or {}).items():
        (folder / name).write_text(text, encoding="utf-8", newline="")
    program = folder / "program.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, folder / "program.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=folder)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace").replace("\r\n", "\n")
    return output.splitlines()


def reading(steps: str) -> str:
    return "read the file person.json and call it page\ndata is the JSON in page\n" + steps


def test_a_json_value_is_read_inside_and_turned_into_alankar_s_values(tmp_path):
    shown = run(reading(
        "show data's name\n"
        "show (data's age as a whole number) plus 1\n"
        "marks is data's marks as a list of numbers\n"
        "show the average of marks\n"
        "for each mark in data's marks:\n    show mark\n"
        "show data's member as yes or no\n"
        "show data's home is null\n"
        "show data's name is not null\n"
        "show the fields of data\n"
        "show the length of data's marks\n"
        "show item 2 of data's marks\n"
        "show the kind of data's marks\n"
        "show the kind of data's home\n"
        "show data's city\n"
        "prices is data's prices as a table of whole numbers\n"
        "show prices for \"book\"\n"
        "grid is data's grid as a list of lists of whole numbers\n"
        "show item 2 of (item 2 of grid)\n"
        "show data's age as text joined with \" years\"\n"), tmp_path, {"person.json": PERSON})
    assert shown == ["Asha", "21", "83.8333333333333", "88", "92.5", "71", "yes", "yes", "yes",
                     "name, age, marks, member, home, city, prices, grid", "3", "92.5", "list", "null", "पुणे",
                     "120", "4", "20 years"]


def test_showing_a_json_value_shows_text_as_it_is_and_the_rest_as_json(tmp_path):
    shown = run(reading("show data's name\nshow data's marks\nshow data's prices\nshow data's home\n"
                        "show data's member\n"), tmp_path, {"person.json": PERSON})
    assert shown == ["Asha", "[88, 92.5, 71]", '{"pen": 15, "book": 120}', "null", "true"]


def test_what_as_json_writes_the_json_in_reads_back(tmp_path):
    shown = run('student is a student with name "Ravi Rao" and marks (a list of 70, 85)\n'
                "written is student as JSON\n"
                "back is the JSON in written\n"
                "show back's name\n"
                "show the sum of (back's marks as a list of whole numbers)\n", tmp_path)
    assert shown == ["Ravi Rao", "155"]


def test_escapes_and_letters_from_every_language_are_read(tmp_path):
    shown = run(reading("show data's a\nshow data's b\nshow data's c\nshow the length of data's c\n"), tmp_path,
                {"person.json": '{"a": "say \\"hi\\"\\tthere", "b": "caf\\u00e9 \\ud83d\\ude00", "c": "पुणे"}'})
    assert shown == ['say "hi"\tthere', "café 😀", "पुणे", "4"]


def test_a_mistake_in_the_json_is_caught_by_try(tmp_path):
    shown = run('try to data is the JSON in "{oops}"; if that fails:\n    show "not JSON"\n', tmp_path)
    assert shown == ["not JSON"]


@pytest.mark.parametrize("text, said", [
    ('{"name": "Asha",}', "on line 1, at letter 17, a comma in an object is followed by another field (there is a "
                          "comma after the last one, which JSON doesn't allow), but there is '}'."),
    ("{'name': 'Asha'}", "on line 1, at letter 2, a field's name is in double quotes, not single quotes, but there "
                         "is ''name': 'Asha'}'."),
    ('{\n  "name": "Asha"\n  "age": 20\n}', "on line 3, at letter 3, a field of an object is followed by a comma, or "
                                           "by } at the end of the object, but there is '\"age\": 20'."),
    ("[1, 2, 3", "on line 1, at letter 9, the list that starts with the [ on line 1, at letter 1, never ends (its ] "
                 "is missing), but there is the end of the text."),
    ('{"a": True}', "on line 1, at letter 7, JSON writes true, false and null in small letters, and nothing else in "
                    "their place, but there is 'True}'."),
    ("", "the text is empty."),
    ('{"a": 1} {"b": 2}', "on line 1, at letter 10, the JSON value has ended (a JSON text is one value: put several "
                          "in a list, [ ... ]), but there is '{\"b\": 2}'."),
    ('{"a": "line\nbreak"}', "on line 1, at letter 12, text in double quotes can't go onto a new line (write \\n "
                             "for a new line inside it), or its closing \" is missing, but there is the end of the "
                             "line."),
    ("[01]", "on line 1, at letter 2, a number in JSON doesn't start with 0 unless it is 0 (or 0.5), but there is "
             "'01]'."),
    ("[NaN]", "on line 1, at letter 2, JSON has no NaN or Infinity: only ordinary numbers, but there is 'NaN]'."),
    ('"never ends', "on line 1, at letter 1, text starts with this \" and never ends (its closing \" is missing), "
                    "but there is '\"never ends'."),
])
def test_json_with_a_mistake_says_where_and_what(tmp_path, text, said):
    shown = run("read the file bad.json and call it page\ndata is the JSON in page\nshow data\n", tmp_path,
                {"bad.json": text}, ok=False)
    assert shown[-1] == "Line 2: 'data is the JSON in page'. This isn't JSON: " + said


@pytest.mark.parametrize("step, said", [
    ("x is data's nmae", "The JSON object has no field \"nmae\". Its fields are: name, age, marks, member, home, "
                         "city, prices, grid."),
    ("x is item 4 of data's marks", "The JSON list has 3 items, so there is no item 4."),
    ("x is data's name's first", "The JSON value has no field \"first\": it is text, not an object."),
    ("x is data's name as a number", "The JSON value is \"Asha\" (text), not a number."),
    ("x is data's marks as a list of whole numbers",
     "Item 2 of the list is 92.5, which isn't a whole number (use 'as a number' for one with decimals)."),
    ("x is data's home as text", "The JSON value is null (nothing), not text. Check for it first: 'if ... is null'."),
    ("x is data's marks as a table of numbers", "The JSON value is a list, not a table (an object)."),
    ("x is data's prices as a table of yes or no values",
     "The field \"pen\" is 15 (a number), not yes or no (true or false)."),
    ("for each p in data's prices:\n    show p", "'for each' goes through a JSON list, and this is an object. To go "
                                                 "through its fields, use 'for each name in the fields of ...'."),
])
def test_reading_what_isn_t_there_says_what_is(tmp_path, step, said):
    shown = run(reading(step + "\nshow \"done\"\n"), tmp_path, {"person.json": PERSON}, ok=False)
    assert shown[-1].endswith(said), shown[-1]


def test_numbers_sent_as_text_can_be_numbers(tmp_path):
    shown = run(reading('show (data\'s price as a number) times 2\n'), tmp_path, {"person.json": '{"price": "41.5"}'})
    assert shown == ["83"]


def test_mistakes_found_before_the_program_runs():
    assert "'the JSON in' reads text, but '5' is a whole number." in problem("data is the JSON in 5\n")
    assert "To write a value as JSON text, use 'as JSON'" in problem(
        "scores is a list of 1, 2\ndata is the JSON in scores\n")
    said = problem('page is "[1]"\nn is page as a list of numbers\n')
    assert "'as a list of numbers' turns a JSON value into Alankar's own, but 'page' is text." in said
    assert "write 'the JSON in page as a list of numbers'" in said
    assert "Only a JSON value can be null" in problem("x is 5\nshow x is null\n")
    assert "can't be used with exact decimals" in problem(
        'use exact decimals\ndata is the JSON in "[1.5]"\nn is data as a list of numbers\n')
    said = problem('data is the JSON in "[1]"\nshow data plus 1\n')
    assert "a JSON value" in said


def test_a_json_value_can_t_be_given_a_new_item_by_its_loop_name():
    said = problem('data is the JSON in "[1, 2]"\nfor each x in data:\n    x is 5\n')
    assert "an item of a JSON list" in said


def test_bare_metal_says_it_can_t_read_json():
    from alankar.checker.bare_metal import PILLARS
    assert PILLARS["JsonValue"] == "reading JSON"

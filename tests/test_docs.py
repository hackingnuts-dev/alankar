"""alankar docs: documentation made from a program's notes, kinds and tests."""

from alankar.tools import cli

LIBRARY = """note: Shapes: working out areas and the like.

note: How many sides a square has.
sides is always 4

light is one of red, amber, green

note: Doubles a number.
to double a number:
    give back number times 2

to greet a person with greeting "Hello":
    note: Says hello to someone, with the greeting given.
    show greeting joined with ", " joined with person

to count up to a limit:
    n is 1
    while n is at most limit:
        give each n
        add 1 to n

to helper:
    show "inside"

keep helper private to this file

test that double 21 is 42
"""


def test_docs_describe_the_program_its_sentences_and_values(tmp_path, capsys):
    program = tmp_path / "shapes.alk"
    program.write_text(LIBRARY, encoding="utf-8")
    assert cli.main(["docs", str(program)]) == 0
    assert "Wrote" in capsys.readouterr().out
    docs = (tmp_path / "shapes.md").read_text(encoding="utf-8")
    assert docs.startswith("# shapes.alk\n\nShapes: working out areas and the like.\n")
    assert "### double\n\nDoubles a number.\n\n```alankar\nto double a number:\n```" in docs
    assert "- **Given:** a whole number, called `number` inside it\n- **Gives back:** a whole number" in docs
    assert "- **Examples** (checked by `alankar test`): `double 21` is `42`" in docs
    assert "Says hello to someone, with the greeting given." in docs
    assert "- **Given:** text, called `person` inside it" in docs
    assert "- **Named value:** `greeting` (`\"Hello\"` when it is left out)" in docs
    assert "- **Gives each:** a whole number, one at a time" in docs
    assert "- `sides is always 4`: How many sides a square has." in docs
    assert "- `light is one of red, amber, green`" in docs
    assert "helper" not in docs  # kept private to the file


def test_docs_go_where_they_are_asked_to(tmp_path):
    program = tmp_path / "hello.alk"
    program.write_text('show "hi"\n', encoding="utf-8")
    (tmp_path / "out").mkdir()
    assert cli.main(["docs", str(program), "-o", str(tmp_path / "out" / "help.md")]) == 0
    assert (tmp_path / "out" / "help.md").read_text(encoding="utf-8").startswith("# hello.alk")

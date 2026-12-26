"""The pattern table is data; make sure it loads and that every sentence it names can be built."""

import pytest

from alankar.reader.matcher import _BUILDERS
from alankar.reader.patterns import PatternTableError, Slot, Word, load_table, parse_pattern_file


def test_core_table_loads_and_every_sentence_has_a_builder():
    table = load_table()
    assert {s.name for s in table.sentences} == set(_BUILDERS)
    for sentence in table.sentences:
        assert sentence.meaning, sentence.name
        assert sentence.examples, f"{sentence.name} needs at least one example"


GAME_SENTENCES = {"frame", "closing", "full", "fill", "draw", "animate", "hide", "face", "pressed", "play", "sound", "move", "apply", "bounce", "keep"}


def test_every_example_in_the_table_is_valid_alankar():
    from alankar.compiler import analyse
    for sentence in load_table().sentences:
        for example in sentence.examples:
            program = example
            if example.rstrip().endswith(":"):  # a line that starts a group of steps needs a step
                # (steps kept in Task Scheduler have no window: they show a notification instead)
                program += "\n    show a notification \"1\"" if "even after a restart" in example else "\n    show 1"
            if sentence.name == "otherwise":  # and 'otherwise' needs an if above it
                program = "if yes:\n    show 1\n" + program
            if sentence.name in ("stop", "skip"):  # and these belong inside a loop
                program = "do this 2 times:\n    " + program
            if sentence.name == "give":  # and this inside a taught sentence
                program = "to double a number:\n    " + program
            if sentence.name == "test":  # its example tests a taught sentence
                program = "to double a number:\n    give back number times 2\n\n" + program
            if example.startswith("record "):  # a line is recorded only where a record is kept
                program = "keep a record of what happens\n" + program
            if sentence.name == "control":  # a control goes in a window
                program = "create a window called Calculator\n" + program
            if sentence.name in ("event", "windows"):  # and these need the window and controls they name
                program = ("create a window called Calculator\nadd a button called equals\n"
                           "add a list called basket\nadd a text box called display\n" + program)
            if sentence.name == "hardware":  # a change to the computer: only after 'allow hardware changes'
                program = "allow hardware changes\n" + program
            if sentence.name in GAME_SENTENCES:  # a game's sentences need its window
                program = 'create a game window showing "Game"\n' + program
            if sentence.name == "request":  # a website's address: on a website, answered with a reply
                program = 'serve a website on port 8000\n' + example + '\n    reply with "hi"'
            if sentence.name in ("reply", "website"):  # and these answer a request
                program = ('remember an order with item "tea"\nserve a website on port 8000\nwhen someone asks for /:\n'
                           + ('    reply with "bye"\n' if sentence.name == "website" else "") + "    " + example)
            if sentence.name == "remember" and example.startswith("forget"):  # (records to forget)
                program = 'remember a student with name "Asha" and marks 88\n' + program
            if sentence.name == "live":  # a connection to hear from, or a website's live address to send to
                if "from chat" in example:
                    program = 'open a live connection to "ws://localhost:8000/chat" and call it chat\n' + program
                elif "/chat" in example:
                    program = 'serve a website on port 8000\n' + (
                        program if example.startswith("when") else
                        "when a message arrives at /chat:\n    " + example)
            if sentence.name == "robot" and not example.startswith("use the robot"):  # a robot that has the part
                robot = ("arm" if " the hand" in example or " the arm" in example or "elbow" in example else
                         "balancer" if "level" in example else "rover")
                program = f'use the robot "{robot}"\n' + program
                if example.startswith("this must"):
                    program = program.replace(example, "repeat 3 times:\n    " + example)
                if example.startswith("drive towards"):
                    program = program.replace(example, "find the red ball in the camera\n" + example)
                if example.endswith(":"):
                    program += "\n    stop the motors"
            if sentence.name == "relocating":  # moving and renaming: only inside a plan of changes
                program = "plan these changes:\n    " + example
            if sentence.name == "when":  # and this inside 'depending on'
                program = "depending on 3:\n" + "\n".join("    " + l for l in program.splitlines())
            problems = [p for p in analyse(program).problems
                        if "don't know the name" not in p.what and "might not have a value" not in p.what
                        and "can't find the" not in p.what]  # the file or package an example uses isn't here
            assert not problems, f"{sentence.name} example {example!r}: {problems}"


def test_parse_a_sentence_block():
    [s] = parse_pattern_file(
        "show:\n    means: Writes it.\n    example: show 1\n    Show {value}\n    print {value}\n",
        "x.patterns",
    )
    assert s.name == "show" and s.meaning == "Writes it." and s.examples == ("show 1",)
    assert [f.parts for f in s.forms] == [(Word("show"), Slot("value")), (Word("print"), Slot("value"))]


@pytest.mark.parametrize("bad", [
    "show {value}",                                   # a form outside any sentence
    "show:\n    means: x\n    show {thing}",          # unknown slot
    "show:\n    means: x",                            # no forms
    "show:\n    show {value}",                        # no meaning
])
def test_badly_written_tables_are_reported(bad):
    with pytest.raises(PatternTableError):
        parse_pattern_file(bad, "x.patterns")

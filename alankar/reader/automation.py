"""Reading the automation pillar's values, blocks and sentences (alankar/bridges/automation/pillar.py).

Blocks and sentences (patterns/core.patterns: 'planning', 'relocating', 'undoing', 'programs'):

    plan these changes:                              plan these changes, keeping the undo in "tidy.undo":
    move the file F to G                             rename the file F to "new name"
    undo the changes in "changes.undo"
    open the program "notepad" and call it editor
    type "Hello" into editor                         type "Asha" into the box "Name" of form
    fill in form with details                        click "Save" in editor
    press "ctrl+s" in editor                         close the program window editor

Before a value:

    the window titled "Order form"     the text showing in editor     the text in the box "Total" of form
    the controls in form"""

from __future__ import annotations

from .lexer import SourceLine
from .tree import AutoStep, AutoValue, FileMove, Plan, Set, TextLiteral


def _value(captured, key, line):
    from .values import read_value
    return read_value(captured[key], line)


def build_plan(line: SourceLine, captured, patterns) -> Plan:
    from .matcher import read_file_name
    return Plan(line, read_file_name(captured["file"], line) if "file" in captured else None)


def build_file_move(line: SourceLine, captured, patterns) -> FileMove:
    from .matcher import read_file_name
    op = line.tokens[0].value  # move, rename
    target = read_file_name(captured["file2"], line) if op == "move" else _value(captured, "value", line)
    return FileMove(line, op, read_file_name(captured["file"], line), target)


def build_undo(line: SourceLine, captured, patterns) -> AutoStep:
    from .matcher import read_file_name
    return AutoStep(line, "undo", [read_file_name(captured["file"], line)])


def build_program(line: SourceLine, captured, patterns):
    first = line.tokens[0].value
    if first == "open":  # open the program "notepad" and call it editor
        name = captured["name"][0]
        program = _value(captured, "value", line)
        return Set(line, name.value, name.span, AutoValue(line, "open", [program], span=program.span))
    if first == "type":
        text = _value(captured, "value", line)
        if "value3" in captured:  # type X into the box B of W
            box, window = _value(captured, "value2", line), _value(captured, "value3", line)
        else:
            window = _value(captured, "value2", line)
            box = TextLiteral(line, "", span=window.span)
        return AutoStep(line, "type", [window, box, text])
    if first == "fill":
        return AutoStep(line, "fill", [_value(captured, "value", line), _value(captured, "value2", line)])
    if first in ("click", "press"):
        return AutoStep(line, first, [_value(captured, "value2", line), _value(captured, "value", line)])
    return AutoStep(line, "close", [_value(captured, "value", line)])  # close the program window W


BUILDERS = {"planning": build_plan, "relocating": build_file_move, "undoing": build_undo, "programs": build_program}


def automation_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    line = parser.line
    if parser.at("the", "window", "titled"):
        parser.i += 3
        title = parser.unary()
        return AutoValue(line, "window", [title], span=parser.span(start))
    if parser.at("the", "text", "showing", "in"):
        parser.i += 4
        window = parser.unary()
        return AutoValue(line, "read", [window, TextLiteral(line, "", span=window.span)], span=parser.span(start))
    if parser.at("the", "text", "in", "the", "box"):
        parser.i += 5
        box = parser.unary()
        parser.expect("of")
        window = parser.unary()
        return AutoValue(line, "read", [window, box], span=parser.span(start))
    if parser.at("the", "controls", "in"):
        parser.i += 3
        window = parser.unary()
        return AutoValue(line, "controls", [window], span=parser.span(start))
    return None

"""The automation pillar's values, blocks and sentences, and the bridge function each becomes.

Changes to files (shown, asked about, and only then made; with an undo):

    plan these changes:                         (or: plan these changes, keeping the undo in "tidy.undo":)
        move the file "a.jpg" to "Pictures/"    (into a folder: ends with /, or is a folder)
        rename the file "b.txt" to "c.txt"
        copy the file ... to ...                (as anywhere else, but planned)
        delete the file ...                     (to the Recycle Bin)
        make the folder ...
    undo the changes in "changes.undo"          (shown and asked about too)

Using other programs (Windows' UI Automation):

    open the program "notepad" and call it editor
    form is the window titled "Order form"
    type "Hello" into editor                    type "Asha" into the box "Name" of form
    fill in form with details                   (a table of box names to text)
    click "Save" in editor                      (asks first)
    press "ctrl+s" in editor                    (asks first, unless the keys only move about)
    close the program window editor
    the text showing in editor, the text in the box "Total" of form, the controls in form

Never on websites, never passwords; and each click, and each key that could change or send something, is asked
about first.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, RecordKind

APP_WINDOW = RecordKind("program window", (("title", Kind.TEXT), ("program", Kind.TEXT), ("id", Kind.WHOLE)))
TEXTS = ListKind(Kind.TEXT)
RECORDS = (APP_WINDOW,)


@dataclass(frozen=True)
class Operation:
    symbol: str
    takes: tuple
    gives: object
    words: str


OPERATIONS = {
    # changes to files
    "plan begin": Operation("alk_au_plan_begin", (Kind.TEXT,), None, "plan these changes"),
    "move": Operation("alk_au_plan_move", (Kind.TEXT, Kind.TEXT), None, "move the file"),
    "rename": Operation("alk_au_plan_rename", (Kind.TEXT, Kind.TEXT), None, "rename the file"),
    "copy_file": Operation("alk_au_plan_copy", (Kind.TEXT, Kind.TEXT), None, "copy the file"),
    "delete_file": Operation("alk_au_plan_delete", (Kind.TEXT,), None, "delete the file"),
    "make_folder": Operation("alk_au_plan_folder", (Kind.TEXT,), None, "make the folder"),
    "plan preview": Operation("alk_au_plan_preview", (), Kind.TEXT, "plan these changes"),
    "plan count": Operation("alk_au_plan_count", (), Kind.WHOLE, "plan these changes"),
    "plan carry out": Operation("alk_au_plan_carry_out", (Kind.TEXT,), Kind.TEXT, "plan these changes"),
    "undo preview": Operation("alk_au_undo_preview", (Kind.TEXT,), Kind.TEXT, "undo the changes in"),
    "undo count": Operation("alk_au_undo_count", (), Kind.WHOLE, "undo the changes in"),
    "undo carry out": Operation("alk_au_undo_carry_out", (Kind.TEXT,), Kind.TEXT, "undo the changes in"),
    # other programs
    "open": Operation("alk_au_open", (Kind.TEXT,), APP_WINDOW, "open the program"),
    "window": Operation("alk_au_window", (Kind.TEXT,), APP_WINDOW, "the window titled"),
    "type": Operation("alk_au_type", (APP_WINDOW, Kind.TEXT, Kind.TEXT), None, "type ... into"),
    "fill": Operation("alk_au_fill", (APP_WINDOW, TEXTS, TEXTS), None, "fill in ... with"),
    "click question": Operation("alk_au_click_question", (APP_WINDOW, Kind.TEXT), Kind.TEXT, "click"),
    "click": Operation("alk_au_click", (APP_WINDOW, Kind.TEXT, Kind.TEXT), None, "click ... in"),
    "press question": Operation("alk_au_press_question", (APP_WINDOW, Kind.TEXT), Kind.TEXT, "press"),
    "press": Operation("alk_au_press", (APP_WINDOW, Kind.TEXT, Kind.TEXT), None, "press ... in"),
    "close": Operation("alk_au_close", (APP_WINDOW,), None, "close the program window"),
    "read": Operation("alk_au_read", (APP_WINDOW, Kind.TEXT), Kind.TEXT, "the text in"),
    "controls": Operation("alk_au_controls", (APP_WINDOW,), TEXTS, "the controls in"),
}


def automation_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import AutoStep, AutoValue, FileMove, Plan, Teach
    for node in _every_node(sentences):
        if isinstance(node, (AutoStep, AutoValue, FileMove, Plan)):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from automation_nodes(sentence.body)


def uses_automation(sentences) -> bool:
    return next(automation_nodes(sentences), None) is not None


OTHER_PROGRAMS = {"open", "window", "read", "controls", "type", "fill", "click", "press", "close"}


def works_other_programs(sentences) -> bool:
    """Does the program use other programs (open one, find a window, type, click, read), not only plan changes to
    files? On Linux that is AT-SPI's (libatspi, which comes with the desktop), so the program is linked with glibc."""
    from ...reader.tree import AutoStep, AutoValue
    return any(isinstance(node, (AutoStep, AutoValue)) and node.op in OTHER_PROGRAMS
               for node in automation_nodes(sentences))

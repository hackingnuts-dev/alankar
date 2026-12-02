"""The Checker's rules for windows and the controls in them (the screens and buttons pillar).

A window and its controls are made by sentences at the left edge of the program, so they are all known before
the program's steps are checked: each gets a number of its own (1, 2, 3, ...), which the running program knows it
by. A control's name is not a value: 'display's text' is the text it shows, 'basket's choice' the item chosen
in a list. The steps under 'when ... is clicked:' run after the program's other steps, any number of times and in
any order, so they are checked after those steps, each starting from what is certain once they are done.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..errors import AlankarError
from ..kinds import Kind, ListKind
from ..reader.tree import AddControl, AddToEnd, BinaryOp, CreateWindow, FieldRef, NameRef, Set, WhenEvent, \
    WindowAction, NumberLiteral

# What can happen to each kind of control, and the fields it has (the field's kind).
EVENTS = {"button": ("clicked",), "menu item": ("clicked", "chosen"), "list": ("chosen", "clicked"),
          "text box": ("changed",), "window": ("scrolled",)}
FIELDS = {"window": {"text": Kind.TEXT, "scroll": Kind.DECIMAL}, "button": {"text": Kind.TEXT},
          "text box": {"text": Kind.TEXT}, "label": {"text": Kind.TEXT}, "menu": {"text": Kind.TEXT},
          "menu item": {"text": Kind.TEXT}, "list": {"choice": Kind.TEXT, "items": ListKind(Kind.TEXT)},
          "heading": {"text": Kind.TEXT}, "picture": {"text": Kind.TEXT}}
CHANGEABLE = {"window", "button", "text box", "label", "heading", "picture"}  # their text can be changed
MOVABLE = {"window", "button", "text box", "label", "list", "heading", "picture"}  # (a page's 'offset': parallax)
for _what in MOVABLE:
    FIELDS[_what]["offset"] = Kind.DECIMAL
MOST_CONTROLS = 4000  # (each has a number the running program keeps in a table)
BUTTON = "button"  # in 'when a button is clicked:', the text the button clicked shows


@dataclass
class Control:
    """A window, or something in one: what it is, its number, the window it is in, and where it is made."""
    number: int
    what: str                  # window, button, text box, label, list, menu, menu item
    name: str | None           # (the buttons of a row of buttons have none)
    line: object
    window: int = 0            # the number of the window it is in (0 for a window)
    row: int = 0               # which row of its window it is on (from 0, top to bottom)
    menu: int = 0              # a menu item: the number of its menu
    text: object = None        # the value it shows at first (an Expr), or None: its name
    handlers: list = field(default_factory=list)


def describe(control: Control, windows: dict) -> str:
    """What the editor says about a window or control's name (when the pointer is over it)."""
    if control.what == "window":
        said = f"**{control.name}**: a window, made on line {control.line.number}."
    else:
        inside = next((c.name for c in windows.values() if c.number == control.window), None)
        said = (f"**{control.name}**: {_a(control.what)} in the window '{inside}', made on line "
                f"{control.line.number}.")
    fields = ", ".join(f"'{control.name}'s {field}'" for field in FIELDS[control.what])
    said += f" What it shows: {fields}."
    if control.what in EVENTS:
        said += " Steps for it: " + ", ".join(f"'when {control.name} is {e}:'" for e in EVENTS[control.what][:1]) + "."
    return said


def _a(what: str) -> str:
    return ("an " if what[0] in "aeiou" else "a ") + what


class WindowsChecks:
    """Mixed into the Checker."""

    # --- before the steps: every window and control -----------------------------------------------------------
    def _find_controls(self, sentences: list, top: bool = True) -> None:
        if top:
            self.controls: dict[str, Control] = {}
            self.all_controls: list[Control] = []
            self.handlers: list[WhenEvent] = []
            self._window: Control | None = None
            self._rows: dict[int, int] = {}
        for sentence in sentences:
            if isinstance(sentence, (CreateWindow, AddControl, WhenEvent)):
                if not top or sentence.line.file:
                    what = ("'when ... is " + sentence.event + ":'" if isinstance(sentence, WhenEvent)
                            else "A window" if isinstance(sentence, CreateWindow) else "A control")
                    self._found.append(AlankarError(
                        f"{what} is written at the left edge of the program itself.", at=sentence.line,
                        why="Windows and what is in them are made once, before the program waits for clicks; and "
                            "the steps for a click run after the program's other steps." if not sentence.line.file
                        else "A file the program uses only teaches sentences and fixes values.",
                        fix="Move it to the left edge of the program, outside other steps."))
                    continue
                try:
                    self._found_control(sentence)
                except AlankarError as mistake:
                    self._found.append(mistake)
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                if isinstance(sentence, WhenEvent):
                    continue  # (a when's steps make no windows either, but are checked as steps)
                self._find_controls(inner, top=False)
        if top:
            for handler in self.handlers:
                for sentence in handler.body:
                    self._find_controls([sentence], top=False)

    def _new_control(self, what: str, name: str | None, span, line, **more) -> Control:
        if name is not None and name in self.controls:
            other = self.controls[name]
            raise AlankarError(f"There is already {_a(other.what)} called '{name}', made on line {other.line.number}.",
                               at=line, why="Each window and control needs a name of its own, so it is clear which "
                                            "one is meant.", fix="Choose another name for this one.", span=span)
        if len(self.all_controls) >= MOST_CONTROLS:
            raise AlankarError(f"A program can have at most {MOST_CONTROLS} windows and controls.", at=line,
                               fix="Use a list for many items, instead of a control for each.")
        made = Control(len(self.all_controls) + 1, what, name, line, **more)
        self.all_controls.append(made)
        if name is not None:
            self.controls[name] = made
        return made

    def _found_control(self, sentence) -> None:
        match sentence:
            case CreateWindow(name=name, name_span=span, line=line, title=title):
                self._window = self._new_control("window", name, span, line, text=title)
                self._rows[self._window.number] = 0
            case AddControl(line=line):
                if self._window is None:
                    raise AlankarError("There is no window to put this in yet.", at=line,
                                       why="A button, text box, label, list or menu goes in the window made last.",
                                       fix="Make a window above it first, for example 'create a window called "
                                           "Calculator'.")
                window = self._window.number
                row = self._rows[window]
                if sentence.what == "menu":
                    menu = self._new_control("menu", sentence.name, sentence.name_span, line, window=window,
                                             text=sentence.text)
                    for item, span in sentence.items:
                        self._new_control("menu item", item, span, line, window=window, menu=menu.number)
                    return  # (a menu is at the top of the window, not on a row)
                self._rows[window] = row + 1
                if sentence.what == "row of buttons":
                    for text in sentence.texts:
                        self._new_control("button", None, None, line, window=window, row=row, text=text)
                    return
                self._new_control(sentence.what, sentence.name, sentence.name_span, line, window=window, row=row,
                                  text=sentence.text)
            case WhenEvent(name=name, name_span=span, event=event, line=line):
                if name is None:
                    if any(h.name is None for h in self.handlers):
                        raise AlankarError("There is already a 'when a button is clicked:'.", at=line,
                                           fix="Put all the steps for any button under one of them.")
                    self.handlers.append(sentence)
                    return
                self.handlers.append(sentence)

    # --- the sentences, as they are checked -------------------------------------------------------------------
    def _window_sentence(self, sentence) -> bool:
        """Check one of the windows sentences (or a sentence that changes a control); False if it isn't one."""
        match sentence:
            case CreateWindow(title=title, width=width, height=height, line=line):
                self._shown_text(title, "a window's title")
                for size in (width, height):
                    if size is None:
                        continue
                    if self.kind_of(size) is not Kind.WHOLE:
                        raise AlankarError("A window's size is two whole numbers, its width and its height.",
                                           at=line, fix="For example 'create a window called Shop, 400 by 300'.",
                                           span=size.span)
                    if isinstance(size, NumberLiteral) and not 50 <= size.value <= 10000:
                        raise AlankarError(f"A window can't be {size.value} points across.", at=line,
                                           why="A window is from 50 to 10000 points wide and tall.",
                                           fix="Use a size such as 400 by 300.", span=size.span)
            case AddControl(text=text, texts=texts):
                if text is not None:
                    self._shown_text(text, "what a control shows")
                for each in texts:
                    self._shown_text(each, "what a button shows")
            case WhenEvent():
                pass  # (checked after the program's other steps: see _check_handlers)
            case WindowAction(action=action, name=name, name_span=span, line=line):
                control = self._control(name, span, line)
                if action == "close" and control.what != "window":
                    raise AlankarError(f"Only a window can be closed, and '{name}' is {_a(control.what)}.", at=line,
                                       fix="Close the window it is in.", span=span)
                if action == "clear" and control.what not in ("list", "text box", "label"):
                    raise AlankarError(f"'{name}' is {_a(control.what)}, which can't be cleared.", at=line,
                                       why="'clear' takes every item out of a list, or empties a text box or label.",
                                       fix="Set its text instead, for example \"set " + name + "'s text to ...\".",
                                       span=span)
            case Set(name=name, path=path, line=line) if name in self.controls:
                control = self.controls[name]
                value = sentence.value
                if not path and control.what == "list" and isinstance(value, BinaryOp) and value.op == "plus" and \
                        value.word == "add" and isinstance(value.left, NameRef) and value.left.name == name:
                    sentence.into_list_box = True  # add "Tea" to basket
                    self._shown_text(value.right, "an item of a list")
                    return True
                if path == ["offset"] and control.what in MOVABLE:
                    if self.kind_of(value) not in (Kind.WHOLE, Kind.DECIMAL):
                        raise AlankarError(f"'{name}'s offset' is a number of points, but "
                                           f"'{value.line.text_at(value.span)}' is {_a(str(self.kind_of(value)))}.",
                                           at=line, fix="Use a number, for example 'shop's scroll times 0.5'.",
                                           span=value.span)
                    return True
                if path != ["text"] or control.what not in CHANGEABLE:
                    can = ("its text: \"set " + name + "'s text to ...\"" if control.what in CHANGEABLE
                           else "its items: 'add \"Tea\" to " + name + "', 'clear " + name + "'"
                           if control.what == "list" else "nothing about it while the program runs")
                    what = "'s ".join([name, *path])
                    raise AlankarError(f"'{what}' can't be changed: '{name}' is {_a(control.what)}.", at=line,
                                       why=f"Of {_a(control.what)}, a program can change {can}.",
                                       fix="Change that instead." if control.what in CHANGEABLE or
                                       control.what == "list" else "Take this line out.",
                                       span=sentence.name_span)
                self._shown_text(value, "what a control shows")
            case AddToEnd(name=name, line=line, value=value) if name in self.controls:
                control = self.controls[name]
                if control.what != "list":
                    raise AlankarError(f"'{name}' is {_a(control.what)}, so it has no items to add to.", at=line,
                                       fix="Add items to a list made with 'add a list called ...'.",
                                       span=sentence.name_span)
                self._shown_text(value, "an item of a list")
            case _:
                return False
        return True

    def _shown_text(self, value, what: str) -> None:
        """Text, or a number or yes/no (shown as it would be by 'show')."""
        kind = self.kind_of(value)
        if kind not in (Kind.TEXT, Kind.WHOLE, Kind.DECIMAL, Kind.HUGE, Kind.YES_NO, Kind.DATE):
            raise AlankarError(f"{what[0].upper() + what[1:]} is text, but '{value.line.text_at(value.span)}' is "
                               f"{_a(str(kind))}.", at=value.line,
                               fix="Use text, or a number (it is shown as 'show' would show it).", span=value.span)

    def _control(self, name: str, span, line) -> Control:
        control = self.controls.get(name)
        if control is None:
            import difflib
            close = difflib.get_close_matches(name, self.controls, n=1, cutoff=0.6)
            raise AlankarError(f"There is no window or control called '{name}'.", at=line,
                               fix=f"Did you mean '{close[0]}'?" if close else
                               "Make it first, for example 'add a button called " + name + "'.", span=span)
        return control

    def _control_field(self, expr: FieldRef):
        """display's text, basket's choice, basket's items: the kind, or None if it isn't a control's field."""
        if not (isinstance(expr.record, NameRef) and getattr(self, "controls", None)
                and expr.record.name in self.controls and expr.record.name not in self.names):
            return None
        control = self.controls[expr.record.name]
        fields = FIELDS[control.what]
        if expr.field not in fields:
            said = " and ".join(f"'{expr.record.name}'s {f}'" for f in fields)
            raise AlankarError(f"{_a(control.what).capitalize()} has no '{expr.field}'.", at=expr.line,
                               why=f"Of {_a(control.what)}, a program can use {said}.",
                               fix=f"Use {said.split(' and ')[0]}.", span=expr.span)
        return fields[expr.field]

    def _not_a_value(self, ref: NameRef) -> AlankarError:
        control = self.controls[ref.name]
        use = ("'" + ref.name + "'s text'" if "text" in FIELDS[control.what]
               else "'" + ref.name + "'s choice' or '" + ref.name + "'s items'")
        return AlankarError(f"'{ref.name}' is {_a(control.what)}, not a value.", at=ref.line,
                            why=f"What {_a(control.what)} shows is one of its fields.", fix=f"Use {use}.",
                            span=ref.span)

    # --- after the steps: the steps for clicks ---------------------------------------------------------------
    def _check_handlers(self) -> None:
        """Each 'when ... is clicked:' runs after the program's other steps, as often as it happens and in any
        order: so each starts from the names certain to have a value when those steps are done, and the names it
        gives a value to aren't certain to have one in the others."""
        if self.handlers and not any(c.what == "window" for c in self.all_controls):
            raise AlankarError("There is no window for this to happen in.", at=self.handlers[0].line,
                               fix="Make a window first, for example 'create a window called Calculator'.")
        seen: dict[tuple[int, str], WhenEvent] = {}
        for handler in self.handlers:
            control = None
            if handler.name is not None:
                try:
                    control = self._control(handler.name, handler.name_span, handler.line)
                    if handler.event not in EVENTS.get(control.what, ()):
                        can = EVENTS.get(control.what)
                        raise AlankarError(
                            f"'{handler.name}' is {_a(control.what)}, so it can't be {handler.event}.",
                            at=handler.line,
                            why=f"{_a(control.what).capitalize()} can be {' or '.join(can)}." if can else
                            f"Nothing happens to {_a(control.what)} that a program can wait for.",
                            fix=f"Write 'when {handler.name} is {can[0]}:'." if can else
                            "Wait for a button, a menu item, a list or a text box instead.",
                            span=handler.name_span)
                    key = (control.number, "click")
                    if key in seen:
                        raise AlankarError(f"There are already steps for when '{handler.name}' is "
                                           f"{seen[key].event}, on line {seen[key].line.number}.", at=handler.line,
                                           fix="Put all its steps under one of them.", span=handler.name_span)
                    seen[key] = handler
                    control.handlers.append(handler)
                except AlankarError as mistake:
                    self._found.append(mistake)
                    continue
            elif not any(c.what == "button" for c in self.all_controls):
                self._found.append(AlankarError("There is no button to click.", at=handler.line,
                                                fix="Add one, for example 'add a button called go'."))
                continue
            before, start = set(self.given), set(self.something)
            if handler.name is None:
                self.give(BUTTON, Kind.TEXT, handler.line, handler.line.tokens[2].span)
                self.something.add(BUTTON)
            self.check_steps(handler.body)
            self.given, self.something = before, start & self.something

"""The Translator's part for windows and the controls in them.

Each window and control has the number the Checker gave it; the running program keeps a table of them (see
alankar/runtime/ui.py), and every sentence about one becomes a call to the runtime with that number. Once the
program's other steps are done, the windows appear and the program waits: each click (or choice, or typing) is
one event, the number of the control it happened to, and the steps under its 'when ... is clicked:' run, in the
program itself, so they see and change its names like any other steps. When the last window is closed, there are
no more events and the program ends.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind, ListKind
from ..reader.tree import AddControl, AddToEnd, CreateWindow, FieldRef, NameRef, Set, WhenEvent, WindowAction
from . import instructions as ins
from .instructions import Constant

# The kinds of control, as the runtime knows them.
CONTROL_CODES = {"button": 1, "text box": 2, "label": 3, "list": 4, "heading": 8, "picture": 9}
BUTTON = "button"  # the name 'when a button is clicked:' gives the text of the button clicked


class WindowsTranslation:
    """Mixed into the Translator."""

    controls: list = []        # every window and control (the Checker's Control), in order
    window_handlers: list = []

    def _controls_named(self) -> dict:
        return {c.name: c for c in self.controls if c.name is not None}

    def _number(self, control) -> Constant:
        return Constant(Kind.WHOLE, control.number)

    def _ui(self, tool: str, kind, *operands):
        """One of the runtime's window steps: Windows' own controls (alk_ui_...); built for the web, the page's
        elements (alk_page_...); built for Linux, GTK 4's widgets (alk_gtk_...)."""
        prefix = {"web": "page_", "linux": "gtk_"}.get(self.target, "ui_")
        return self.text_tool(prefix + tool, kind, *operands)

    def _shown(self, expr) -> object:
        """What a control shows, as text (a number or yes/no as 'show' would show it)."""
        return self.as_text(self.text_or_value(expr))

    def window_sentence(self, sentence) -> bool:
        """Translate one of the windows sentences (or a change to a control); False if it isn't one."""
        named = self._controls_named() if self.controls else {}
        match sentence:
            case CreateWindow(width=width, height=height, line=line):
                self._for_windows(line)
                [window] = [c for c in self.controls if c.line is line]
                size = [self.value(v) if v is not None else Constant(Kind.WHOLE, 0) for v in (width, height)]
                self._ui("window", Kind.YES_NO, self._number(window), self._shown(sentence.title), *size)
            case AddControl(line=line):
                self._for_windows(line)
                for control in (c for c in self.controls if c.line is line):
                    window = Constant(Kind.WHOLE, control.window)
                    if control.what == "menu":
                        self._ui("menu", Kind.YES_NO, self._number(control), window,
                                       self._shown(control.text))
                    elif control.what == "menu item":
                        self._ui("menu_item", Kind.YES_NO, self._number(control),
                                       Constant(Kind.WHOLE, control.menu), Constant(Kind.TEXT, _shown_name(control)))
                    else:
                        if control.what == "picture" and self.target != "web":
                            raise AlankarError("A picture can only be shown in a page for now, not in a Windows "
                                               "window.", at=line, fix="Build the program for the web: 'alankar "
                                                                      "build for web'.")
                        text = (self._shown(control.text) if control.text is not None
                                else Constant(Kind.TEXT, _shown_name(control) if control.what in ("button", "heading")
                                              else ""))
                        code = CONTROL_CODES[control.what]
                        if control.what == "heading" and self.target != "web":
                            code = CONTROL_CODES["label"]  # (a Windows window shows a heading as a label)
                        self._ui("add", Kind.YES_NO, self._number(control), Constant(Kind.WHOLE, code), window,
                                       Constant(Kind.WHOLE, control.row), text)
            case WhenEvent():
                pass  # (its steps run from the event loop, after the program's other steps)
            case WindowAction(action=action, name=name):
                self._ui(f"{action}", Kind.YES_NO, self._number(named[name]))
            case Set(name=name, value=value, path=["offset"]) if name in named:
                self._ui("set_offset", Kind.YES_NO, self._number(named[name]),
                         self.as_kind(self.value(value), Kind.DECIMAL))
            case Set(name=name, value=value) if name in named and sentence.into_list_box:
                self._ui("list_add", Kind.YES_NO, self._number(named[name]), self._shown(value.right),
                               Constant(Kind.WHOLE, 0))
            case Set(name=name, value=value) if name in named:
                self._ui("set_text", Kind.YES_NO, self._number(named[name]), self._shown(value))
            case AddToEnd(name=name, value=value, at_start=at_start) if name in named:
                self._ui("list_add", Kind.YES_NO, self._number(named[name]), self._shown(value),
                               Constant(Kind.WHOLE, int(at_start)))
            case _:
                return False
        return True

    def control_value(self, expr):
        """display's text, basket's choice, basket's items; None if it isn't a control's field."""
        if not (self.controls and isinstance(expr, FieldRef) and isinstance(expr.record, NameRef)):
            return None
        control = self._controls_named().get(expr.record.name)
        if control is None or expr.record.kind is not None:  # (a name of the program's own, not a control)
            return None
        tool, kind = {"text": ("text", Kind.TEXT), "choice": ("choice", Kind.TEXT),
                      "items": ("items", ListKind(Kind.TEXT)), "scroll": ("scroll", Kind.DECIMAL),
                      "offset": ("offset", Kind.DECIMAL)}[expr.field]
        return self._ui(tool, kind, self._number(control))

    def _for_windows(self, line) -> None:
        if self.target not in ("windows", "web", "linux"):
            raise AlankarError(f"Windows can only be built for Windows, Linux or the web for now, not for "
                               f"{self.target}.",
                               at=line,
                               fix="Put the window and its steps inside 'if building for windows:', or build the "
                                   "program for windows.")

    def event_loop(self) -> None:
        """After the program's other steps: show the windows, then run the steps for each click until the last
        window is closed."""
        if not any(c.what == "window" for c in self.controls):
            return
        live = bool(getattr(self, "live_handlers", None))
        if live:  # (a message wakes the window's loop)
            self.text_tool("live_windowed", Kind.YES_NO)
        self._ui("show", Kind.YES_NO)
        top, done = self.label(), self.label()
        event = self.hidden_name("event")
        self.out.append(ins.Label(top))
        self.out.append(ins.StoreName(event, self._ui("next_event", Kind.WHOLE)))
        happened = ins.NamedValue(event, Kind.WHOLE)
        self._go_if(happened, 0, done)  # 0: the last window was closed
        if live:  # a message on a live connection: its steps
            from ..bridges.web.pillar import LIVE_EVENT
            message, carry_on, take = self.label(), self.label(), self.label()
            is_message = self.temporary(Kind.YES_NO)
            self.out.append(ins.Compare(is_message, "is", happened, Constant(Kind.WHOLE, LIVE_EVENT)))
            self.out.append(ins.Branch(is_message, message, carry_on))
            self.out.append(ins.Label(message))
            connection, none = self.live_next(False)
            self.out.append(ins.Branch(none, top, take))
            self.out.append(ins.Label(take))
            self.live_dispatch(connection, top)
            self.out.append(ins.Label(carry_on))
        any_button = next((h for h in self.window_handlers if h.name is None), None)
        named = self._controls_named()
        for handler in self.window_handlers:
            if handler.name is None or handler.name not in named:
                continue
            steps, after = self.label(), self.label()
            same = self.temporary(Kind.YES_NO)
            self.out.append(ins.Compare(same, "is", happened, self._number(named[handler.name])))
            self.out.append(ins.Branch(same, steps, after))
            self.out.append(ins.Label(steps))
            self.steps(handler.body)
            self.out.append(ins.Jump(top))
            self.out.append(ins.Label(after))
        if any_button is not None:  # any other button: its text is the name 'button'
            steps = self.label()
            is_button = self._ui("is_button", Kind.YES_NO, happened)
            self.out.append(ins.Branch(is_button, steps, top))
            self.out.append(ins.Label(steps))
            self.store(BUTTON, self._ui("text", Kind.TEXT, happened))
            self.steps(any_button.body)
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(done))

    def _go_if(self, value, number: int, where: int) -> None:
        same, carry_on = self.temporary(Kind.YES_NO), self.label()
        self.out.append(ins.Compare(same, "is", value, Constant(Kind.WHOLE, number)))
        self.out.append(ins.Branch(same, where, carry_on))
        self.out.append(ins.Label(carry_on))


def _shown_name(control) -> str:
    """A button or menu item with no 'showing' shows its name, starting with a capital: quit -> Quit."""
    name = control.name or ""
    return name[:1].upper() + name[1:]

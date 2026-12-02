"""Translator, live connections. A connection is a value the program holds (its number). Its messages are handled
after the program's other steps, like a window's clicks:

    top:  connection = the next message's connection (waiting for one), or none once every connection has closed
          for each 'when a message arrives from chat:': if it is chat, message = its text, then its steps
          go to top

In a program with a window, the window's loop does this instead, when a message wakes it (LIVE_EVENT: see
translator/windows.py); in a page, the page's loop hands over messages the same way. The website's own live
connections ('when a message arrives at /chat:') are its requests' business: see translator/web.py.
"""

from __future__ import annotations

from ..kinds import Kind
from ..reader.tree import LiveEvent, OpenLive, Send, SendEveryone, WindowAction
from . import instructions as ins
from .instructions import Constant, NamedValue


class LiveTranslation:
    """Mixed into the Translator."""

    live_handlers: list = []

    def live_sentence(self, sentence) -> bool:
        from ..bridges.web.pillar import LIVE
        match sentence:
            case OpenLive(address=address, name=name):
                opened = self.text_tool("live_open", LIVE, self.value(address))
                self.after_risky()  # nothing may answer
                self.store(name, opened)
            case Send(value=value, channel=channel, kind=kind) if kind == LIVE:
                self.text_tool("live_send", Kind.YES_NO, self.value(channel),
                               self.as_text(self.text_or_value(value)))
            case SendEveryone(value=value, path=path):
                self.text_tool("web_live_send_all", Kind.YES_NO, Constant(Kind.TEXT, path),
                               self.as_text(self.text_or_value(value)))
            case WindowAction(action="close", name=name) if getattr(sentence, "live", False):
                self.text_tool("live_close", Kind.YES_NO, NamedValue(name, LIVE))
            case LiveEvent():
                pass  # (its steps run when a message comes: see live_loop)
            case _:
                return False
        return True

    def live_dispatch(self, connection, top: int) -> None:
        """The steps for the connection a message came on (connection: the value), then back to top."""
        from ..bridges.web.pillar import LIVE
        for handler in self.live_handlers:
            steps, after = self.label(), self.label()
            same = self.text_tool("live_same", Kind.YES_NO, connection, NamedValue(handler.name, LIVE))
            self.out.append(ins.Branch(same, steps, after))
            self.out.append(ins.Label(steps))
            self.store("message", self.text_tool("live_taken", Kind.TEXT))
            self.steps(handler.body)
            self.out.append(ins.Jump(top))
            self.out.append(ins.Label(after))
        self.out.append(ins.Jump(top))

    def live_next(self, wait: bool):
        """The connection of the next message (a hidden name), and whether there was none."""
        from ..bridges.web.pillar import LIVE
        connection = self.hidden_name("connection")
        self.out.append(ins.StoreName(connection, self.text_tool("live_next", LIVE, Constant(Kind.WHOLE, int(wait)))))
        held = NamedValue(connection, LIVE)
        return held, self.text_tool("live_none", Kind.YES_NO, held)

    def live_loop(self) -> None:
        """A program without a window: wait for each message, until every connection has closed."""
        from ..bridges.web.pillar import LIVE_EVENT
        if not self.live_handlers or any(c.what == "window" for c in self.controls):
            return
        top, done, take = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        if self.target == "web":  # (the page's loop: 0 once every connection has closed)
            event = self.hidden_name("event")
            self.out.append(ins.StoreName(event, self.text_tool("page_next_event", Kind.WHOLE)))
            happened = NamedValue(event, Kind.WHOLE)
            self._go_if(happened, 0, done)
            is_message = self.temporary(Kind.YES_NO)
            self.out.append(ins.Compare(is_message, "is", happened, Constant(Kind.WHOLE, LIVE_EVENT)))
            self.out.append(ins.Branch(is_message, take, top))
            self.out.append(ins.Label(take))
            connection, none = self.live_next(False)
            carry_on = self.label()
            self.out.append(ins.Branch(none, top, carry_on))
            self.out.append(ins.Label(carry_on))
        else:
            self.out.append(ins.Label(take))
            connection, none = self.live_next(True)
            carry_on = self.label()
            self.out.append(ins.Branch(none, done, carry_on))
            self.out.append(ins.Label(carry_on))
        self.live_dispatch(connection, top)
        self.out.append(ins.Label(done))

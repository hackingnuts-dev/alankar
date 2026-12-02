"""Checker, live connections: 'open a live connection to ... and call it chat', 'send ... to chat', 'close chat',
'when a message arrives from chat:' (at the left edge; its steps run after the program's others, for each message,
with the name message), and, in a website, 'send ... to everyone at /chat' (an address the website answers live
connections at, with 'when a message arrives at /chat:': see checker/web.py).
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind
from ..reader.tree import LiveEvent, OpenLive, Send, SendEveryone, WindowAction

SHOWN_AS_TEXT = (Kind.TEXT, Kind.WHOLE, Kind.DECIMAL, Kind.HUGE, Kind.YES_NO, Kind.DATE)


class LiveChecks:
    """Mixed into the Checker."""

    def _find_live_handlers(self, sentences: list, top: bool = True) -> None:
        """Every 'when a message arrives from ...:', before the steps are checked."""
        if top:
            self.live_handlers: list[LiveEvent] = []
        for sentence in sentences:
            if isinstance(sentence, LiveEvent):
                if not top or sentence.line.file:
                    self._found.append(AlankarError(
                        f"'{sentence.line.text.strip()}' is written at the left edge of the program.",
                        at=sentence.line,
                        why="Messages are handled after the program's other steps, for as long as its connections "
                            "are open." if not sentence.line.file else
                            "A file the program uses only teaches sentences and fixes values.",
                        fix="Move it to the left edge of the program, outside other steps."))
                    continue
                for other in self.live_handlers:
                    if other.name == sentence.name:
                        self._found.append(AlankarError(
                            f"There are already steps for messages from '{sentence.name}', on line "
                            f"{other.line.number}.", at=sentence.line, fix="Put all its steps under one of them.",
                            span=sentence.name_span))
                        break
                else:
                    self.live_handlers.append(sentence)
                continue
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                self._find_live_handlers(inner, top=False)
        if top:
            for handler in self.live_handlers:
                self._find_live_handlers(handler.body, top=False)

    def _live_sentence(self, sentence) -> bool:
        """Check a sentence about live connections; False if it isn't one."""
        from ..bridges.web.pillar import LIVE
        match sentence:
            case OpenLive(address=address, name=name, name_span=span, line=line):
                self._text(address, "open a live connection to")
                self.give(name, LIVE, line, span)
                self.something.add(name)
                return True
            case Send(value=value, channel=channel) if self._is_live(channel):
                self._shown_as_text(value, "A message")
                sentence.kind = LIVE
                return True
            case SendEveryone(value=value, path=path, line=line):
                self._shown_as_text(value, "A message")
                live = [h for h in getattr(self, "web_handlers", []) if h.method == "LIVE"]
                if not any((h.path.rstrip("/") or "/") == (path.rstrip("/") or "/") for h in live):
                    raise AlankarError(
                        f"The website has no live connections at {path}.", at=line,
                        why="'send ... to everyone at' sends to the connections at an address the website answers "
                            "with 'when a message arrives at ...:'.",
                        fix=f"Write 'when a message arrives at {path}:' at the left edge, or check the address.")
                return True
            case WindowAction(action="close", name=name) if self._is_live_name(name):
                sentence.live = True
                return True
            case LiveEvent():
                return True  # (its steps are checked after the program's others: see _check_live_handlers)
        return False

    def _is_live_name(self, name: str) -> bool:
        from ..bridges.web.pillar import LIVE
        known = self.names.get(name)
        return known is not None and getattr(known, "kind", None) == LIVE

    def _is_live(self, expr) -> bool:
        from ..bridges.web.pillar import LIVE
        from ..reader.tree import NameRef
        if isinstance(expr, NameRef) and expr.name not in self.names:
            return False  # (a new channel, or a mistake the channel's own check explains)
        try:
            return self.kind_of(expr) == LIVE
        except AlankarError:
            return False

    def _shown_as_text(self, value, what: str) -> None:
        from .checker import a
        kind = self.kind_of(value)
        if kind not in SHOWN_AS_TEXT:
            raise AlankarError(f"{what} is text, but '{value.line.text_at(value.span)}' is {a(kind)}.",
                               at=value.line, fix="Send text (a number is sent as text; 'x as JSON' sends a list "
                                                  "or record).", span=value.span)

    def _check_live_handlers(self) -> None:
        """Each 'when a message arrives from chat:' runs after the program's other steps, for each message: it starts
        from the names certain to have a value then, and has the message."""
        if self.live_handlers and getattr(self, "serving", None) is not None:
            self._found.append(AlankarError(
                "A program that serves a website can't open live connections of its own yet.",
                at=self.live_handlers[0].line,
                why="The website answers its own live connections ('when a message arrives at ...:').",
                fix="Open the connection from another program, or from the website's page."))
            return
        for handler in self.live_handlers:
            if not self._is_live_name(handler.name):
                self._found.append(AlankarError(
                    f"There is no live connection called '{handler.name}'.", at=handler.line,
                    why="'when a message arrives from ...:' names a connection the program opens.",
                    fix=f"Open it first: 'open a live connection to \"ws://localhost:8000/chat\" and call it "
                        f"{handler.name}'.", span=handler.name_span))
                continue
            before, start = set(self.given), set(self.something)
            try:
                self.give("message", Kind.TEXT, handler.line, handler.line.tokens[2].span)
                self.something.add("message")
                self.check_steps(handler.body)
            except AlankarError as mistake:
                self._found.append(mistake)
            finally:
                self.given, self.something = before, start & self.something

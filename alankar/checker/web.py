"""Checker, the web pillar: 'serve a website' once, at the left edge; the steps for each address ('when someone asks
for /orders:') at the left edge, after it, each ending in a reply; 'reply' only in those steps; and a page file
('reply with the page rooms.html') read and checked as Alankar, value by value, before the program is built.
"""

from __future__ import annotations

from pathlib import Path

from ..errors import AlankarError
from ..kinds import Kind, ListKind, RecordKind, TableKind
from ..reader.tree import (ForEach, If, PagePart, Reply, ServeWebsite, StopWebsite, TemplateChoice, TemplateLoop,
                           TextLiteral, WebEvent)


class WebChecks:
    """Mixed into the Checker."""

    web_handler = None  # the steps being checked, while they are

    def _find_web_handlers(self, sentences: list, top: bool = True) -> None:
        """Every 'when someone asks for ...:', before the steps are checked; and 'serve a website', once."""
        if top:
            self.web_handlers: list[WebEvent] = []
            self.serving = None
        for sentence in sentences:
            if isinstance(sentence, (WebEvent, ServeWebsite)):
                if not top or sentence.line.file:
                    self._found.append(AlankarError(
                        f"'{sentence.line.text.strip()}' is written at the left edge of the program.",
                        at=sentence.line,
                        why="The website answers requests after the program's other steps, for as long as it runs."
                            if not sentence.line.file else "A file the program uses only teaches sentences and "
                                                           "fixes values.",
                        fix="Move it to the left edge of the program, outside other steps."))
                    continue
                if isinstance(sentence, ServeWebsite):
                    if self.serving is not None:
                        self._found.append(AlankarError(
                            "This program already serves a website, on line "
                            f"{self.serving.line.number}.", at=sentence.line,
                            why="A program serves one website, on one port.",
                            fix="Take out one of the 'serve a website' sentences."))
                    else:
                        self.serving = sentence
                    continue
                sentence.number = len(self.web_handlers)
                self.web_handlers.append(sentence)
                continue
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                self._find_web_handlers(inner, top=False)
        if not top:
            return
        for handler in self.web_handlers:
            self._find_web_handlers(handler.body, top=False)
        if self.web_handlers and self.serving is None:
            first = self.web_handlers[0]
            self._found.append(AlankarError(
                f"'{first.line.text.strip()}' answers a website's requests, and this program doesn't serve one.",
                at=first.line, why="Requests come to a website the program serves, on a port.",
                fix="Serve one at the left edge before it: 'serve a website on port 8000'."))
        if self.serving is not None:
            seen: dict[tuple[str, str], WebEvent] = {}
            for handler in self.web_handlers:
                if handler.line.number < self.serving.line.number:
                    self._found.append(AlankarError(
                        f"'{handler.line.text.strip()}' comes before 'serve a website' (line "
                        f"{self.serving.line.number}).", at=handler.line,
                        why="The steps for an address belong to the website, so they come after it.",
                        fix="Move 'serve a website ...' above it."))
                key = (handler.method, handler.path.rstrip("/") or "/")
                if key in seen:
                    self._found.append(AlankarError(
                        f"There are already steps for {handler.path}, on line {seen[key].line.number}.",
                        at=handler.line, fix="Put all its steps under one of them."))
                seen.setdefault(key, handler)

    def _web_sentence(self, sentence) -> bool:
        """Check a web sentence; False if it isn't one."""
        from .checker import a
        match sentence:
            case ServeWebsite(port=port, folder=folder, line=line):
                kind = self.kind_of(port)
                if kind is not Kind.WHOLE:
                    raise AlankarError(f"A website's port is a whole number, but '{line.text_at(port.span)}' is "
                                       f"{a(kind)}.", at=line, fix="Use a number such as 8000.", span=port.span)
                value = getattr(port, "value", None)
                if isinstance(value, int) and not 1 <= value <= 65535:
                    raise AlankarError(f"A website can't be on port {value}.", at=line,
                                       why="Ports go from 1 to 65535; 8000 is usual while trying a website out.",
                                       fix="Choose another port, such as 8000.", span=port.span)
                program_folder = getattr(self, "program_folder", "")
                if folder and program_folder and not Path(folder).is_absolute() \
                        and not (Path(program_folder) / folder).is_dir():
                    raise AlankarError(f"I can't find the folder \"{folder}\" next to the program.", at=line,
                                       why="'from the folder ...' serves the files in a folder kept with the "
                                           f"program, in {program_folder}.",
                                       fix="Make the folder there, or check its name.")
                return True
            case WebEvent():
                return True  # (its steps are checked after the program's others: see _check_web_handlers)
            case StopWebsite(line=line):
                if self.web_handler is None:
                    raise AlankarError("'stop the website' is used in the steps that answer a request.", at=line,
                                       why="It stops answering once the request being answered has its reply.",
                                       fix="Put it under 'when someone asks for ...:'.")
                return True
            case Reply():
                self._check_reply(sentence)
                return True
            case PagePart(value=value):
                self._not_a_sentence(value, self.kind_of(value, may_be_nothing=True), "shown")
                return True
        return False

    def _check_reply(self, reply: Reply) -> None:
        from .checker import a
        line = reply.line
        if self.web_handler is not None and self.web_handler.method == "LIVE":
            raise AlankarError("A message on a live connection isn't answered with 'reply'.", at=line,
                               why="A live connection stays open, and either side can send at any time.",
                               fix="Send something back with 'send ... to connection', or to everyone with 'send "
                                   f"... to everyone at {self.web_handler.path}'.")
        if self.web_handler is None:
            raise AlankarError("'reply' answers a request, and is used in the steps that answer one.", at=line,
                               why="A website's steps for an address ('when someone asks for /orders:') each end "
                                   "with a reply; outside them, there is no request to answer.",
                               fix="Put it under 'when someone asks for ...:', or use 'show' to show something.")
        if reply.how == "value":
            kind = self.kind_of(reply.value, may_be_nothing=True)
            self._not_a_sentence(reply.value, kind, "sent")
            if kind is Kind.NOTHING:
                raise AlankarError("A reply can't be nothing.", at=line, fix='Reply with something, such as "Done".',
                                   span=reply.value.span)
        if reply.status is not None:
            kind = self.kind_of(reply.status)
            if kind is not Kind.WHOLE:
                raise AlankarError(f"A reply's status is a whole number (404 is not found), but "
                                   f"'{line.text_at(reply.status.span)}' is {a(kind)}.", at=line,
                                   fix="Use a number such as 404.", span=reply.status.span)
        if reply.how == "go":
            kind = self.kind_of(reply.value)
            if kind is not Kind.TEXT:
                raise AlankarError(f"'reply by going to' needs an address, such as /rooms, but "
                                   f"'{line.text_at(reply.value.span)}' is {a(kind)}.", at=line,
                                   fix="Give it the address to go to.", span=reply.value.span)
        if reply.how in ("page", "file"):
            found = self._web_file(reply)
            if reply.how == "page":
                if not reply.parts:
                    from ..reader.web import read_page
                    reply.parts = _as_steps(read_page(found, reply.file), line)
                self.check_steps(reply.parts)

    def _web_file(self, reply: Reply) -> Path:
        """The page or file a reply names, next to the program (a page must be there when the program is built)."""
        folder = Path(getattr(self, "program_folder", "") or ".")
        found = Path(reply.file) if Path(reply.file).is_absolute() else folder / reply.file
        if reply.how == "page" and not found.is_file():
            raise AlankarError(f"I can't find the page \"{reply.file}\" next to the program.", at=reply.line,
                               why="A page is read when the program is built, from the folder the program is in"
                                   f" ({folder.resolve()}).", fix="Put the page there, or check its name.",
                               span=reply.file_span)
        return found

    def _check_web_handlers(self) -> None:
        """Each address's steps run after the program's others, once for each request: each starts from the names
        certain to have a value when those steps are done, and has the request and its form."""
        from ..bridges.web.pillar import FORM, LIVE, REQUEST
        for handler in self.web_handlers:
            before, start = set(self.given), set(self.something)
            self.web_handler = handler
            given = ((("message", Kind.TEXT), ("connection", LIVE)) if handler.method == "LIVE"
                     else (("request", REQUEST), ("form", FORM)))
            try:
                for name, kind in given:
                    self.give(name, kind, handler.line, handler.line.tokens[0].span)
                    self.something.add(name)
                self.check_steps(handler.body)
            finally:
                self.web_handler = None
                self.given, self.something = before, start & self.something
            from .checker import _every_node
            if handler.method != "LIVE" and not any(isinstance(node, Reply) for node in _every_node(handler.body)):
                self._found.append(AlankarError(
                    f"The steps for {handler.path} never reply.", at=handler.line,
                    why="Each request is answered: the browser waits for the reply.",
                    fix='End them with a reply, such as \'reply with "<h1>Hello</h1>"\'.'))

    def _web_field(self, expr):
        """The kind of 'the form's guest' or 'request's path', or None if it isn't one of them."""
        from ..bridges.web.pillar import FORM, REQUEST, REQUEST_FIELDS
        kind = self._chained(expr.record)
        if kind == FORM:
            return Kind.TEXT
        if kind == REQUEST:
            if expr.field not in REQUEST_FIELDS:
                raise AlankarError(f"A request has no '{expr.field}'.", at=expr.line,
                                   why="A request has a method (GET or POST), a path (/orders) and a body (what was "
                                       "sent with it). What a form sent is read with \"the form's ...\".",
                                   fix=f"Use one of them, or \"the form's {expr.field}\".", span=expr.field_span)
            return Kind.TEXT
        return None


def _as_steps(parts: list, line) -> list:
    """A page's parts as steps the program does: its own text, values made safe, loops and choices."""
    steps = []
    for part in parts:
        if isinstance(part, str):
            steps.append(PagePart(line, TextLiteral(line, part, span=line.tokens[-1].span), safe=False))
        elif isinstance(part, TemplateLoop):
            loop_line = part.line
            steps.append(ForEach(loop_line, part.name, loop_line.tokens[2].span, part.source,
                                 _as_steps(part.parts, line)))
        elif isinstance(part, TemplateChoice):
            steps.append(If(part.line, part.condition, _as_steps(part.parts, line),
                            _as_steps(part.otherwise, line) if part.otherwise else None))
        else:
            steps.append(PagePart(part.page_line, part))
    return steps


__all__ = ["WebChecks", "ListKind", "RecordKind", "TableKind"]

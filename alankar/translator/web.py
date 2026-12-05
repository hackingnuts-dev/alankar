"""Translator, the web pillar: serving a website, and the steps that answer each of its addresses.

    web begin (at the very start: the program's own stop, its folder, and how to end a request's memory)
    ... the program's steps ...
        serve (at 'serve a website'), then route each address to its steps
    web run (after the program's other steps: answers requests until 'stop the website')

Each address's steps are a function of their own, which the bridge calls for each request: so in a program that
serves a website, the program's names are kept where every function can reach them (InstructionList.shared).

Memory: a request's steps use memory of their own, given back when they finish (scope begin and end), so a website
can answer requests for ever. A step that changes something that outlives the request (a name of the program, a
list it keeps, 'remember') is done with that memory set aside (scope pause and resume), and what it keeps is first
copied out of the request's memory (Keep).
"""

from __future__ import annotations

from ..errors import AlankarError
from ..kinds import Kind, ListKind, MaybeKind, RecordKind, TableKind, VariantKind
from ..reader.tree import (AsJson, Call, Depending, FieldRef, ForEach, ForRange, If, NameRef, PagePart, Remember, Forget,
                           Repeat, Reply, Send, ServeWebsite, StopWebsite, Teach, WebEvent, While)
from . import instructions as ins
from .instructions import Constant, NamedValue

WEB_TARGETS = ("windows", "linux")  # (on Linux, the same server on POSIX sockets: bridges/web)
_COMPOUND = (If, ForEach, ForRange, Repeat, While, Depending)


def handler_name(handler: WebEvent) -> str:
    return f"web.{handler.method}.{handler.number}"


class WebTranslation:
    """Mixed into the Translator."""

    serves = False          # the program serves a website
    web_handlers: list = []
    web_outer = None        # translating a request's steps: the names that outlive the request
    web_locals: set = set()  # and the names that belong to it
    keeping = False         # translating a step that changes something that outlives the request
    remembering: set = set()  # taught sentences that 'remember' (and so change what outlives a request)

    def _for_web(self, line) -> None:
        if self.target not in WEB_TARGETS:
            raise AlankarError(f"A website can't be served by a program built for {self.target} yet.", at=line,
                               fix="Build it for Windows, or put these steps inside 'if building for windows:'.")

    def web_sentence(self, sentence) -> bool:
        """Translate a web sentence; False if it isn't one."""
        match sentence:
            case ServeWebsite(port=port, folder=folder, everyone=everyone, line=line):
                self._for_web(line)
                self.text_tool("web_serve", Kind.YES_NO, self.value(port), Constant(Kind.TEXT, folder or ""),
                               Constant(Kind.WHOLE, int(everyone)))
                for handler in self.web_handlers:
                    steps = self.temporary(Kind.TEXT)  # (where its function is)
                    self.out.append(ins.FunctionAddress(steps, handler_name(handler)))
                    self.text_tool("web_route", Kind.YES_NO, Constant(Kind.TEXT, handler.method),
                                   Constant(Kind.TEXT, handler.path), steps)
            case WebEvent():
                pass  # (its steps are a function of their own: see web_functions)
            case StopWebsite():
                self.text_tool("web_stop", Kind.YES_NO)
            case PagePart(value=value, safe=safe):
                text = self.as_text(self.text_or_value(value))
                self.text_tool("web_page_value" if safe else "web_page_text", Kind.YES_NO, text)
            case Reply():
                self.reply(sentence)
            case _:
                return False
        return True

    def reply(self, reply: Reply) -> None:
        status = self.value(reply.status) if reply.status is not None else Constant(Kind.WHOLE, 200)
        if reply.how == "page":
            self.text_tool("web_page_begin", Kind.YES_NO)
            self.steps(reply.parts)
            self.text_tool("web_page_end", Kind.YES_NO, status)
        elif reply.how == "file":
            self.text_tool("web_reply_file", Kind.YES_NO, Constant(Kind.TEXT, reply.file))
        elif reply.how == "go":
            self.text_tool("web_go_to", Kind.YES_NO, self.value(reply.value))
        else:
            value = reply.value
            kind = value.kind
            if isinstance(kind, (ListKind, RecordKind, TableKind, VariantKind, MaybeKind)):
                made = self.temporary(Kind.TEXT)
                self.out.append(ins.ToJson(made, self.value(value)))
                self.text_tool("web_reply", Kind.YES_NO, made, status, Constant(Kind.WHOLE, 1))
            else:
                text = self.as_text(self.text_or_value(value))
                how = 1 if isinstance(value, AsJson) else 0
                self.text_tool("web_reply", Kind.YES_NO, text, status, Constant(Kind.WHOLE, how))

    def web_field(self, expr: FieldRef):
        """'the form's guest', 'request's path': None if it isn't one of them."""
        from ..bridges.web.pillar import FORM, REQUEST, REQUEST_FIELDS
        kind = expr.record.kind
        if kind == FORM:
            return self.text_tool("web_form", Kind.TEXT, Constant(Kind.TEXT, expr.field))
        if kind == REQUEST:
            return self.text_tool("web_request", Kind.TEXT, Constant(Kind.WHOLE, REQUEST_FIELDS[expr.field]))
        return None

    def web_begin(self, folder: str) -> None:
        self.text_tool("web_begin", Kind.YES_NO, Constant(Kind.TEXT, folder))

    def web_loop(self) -> None:
        if self.serves:
            self.text_tool("web_run", Kind.YES_NO)

    def web_functions(self, outer: set[str]) -> list:
        """Each address's steps, as a function of its own."""
        functions = []
        for handler in self.web_handlers:
            saved = self.out
            self.out = []
            self.web_outer = set(outer) | _outer_aliases(handler.body, outer)
            self.web_locals = _given_in(handler.body) - self.web_outer - {"request", "form"}
            try:
                self.text_tool("scope_begin", Kind.YES_NO)
                if handler.method == "LIVE":  # a message: what it says, and the connection it came on
                    from ..bridges.web.pillar import LIVE
                    self.web_locals |= {"message", "connection"}
                    self.store("message", self.text_tool("web_live_message", Kind.TEXT))
                    self.store("connection", self.text_tool("web_live_connection", LIVE))
                self.steps(handler.body)
                self.text_tool("scope_end", Kind.YES_NO)
                self.text_tool("web_flush", Kind.YES_NO)  # (what it showed: a website's log, as it goes)
                body = self.out
            finally:
                self.out = saved
                self.web_outer, self.web_locals = None, set()
            functions.append(ins.Function(handler_name(handler), [], None, body, "", handler=True))
        return functions

    def web_keeps(self, sentence) -> bool:
        """In a request's steps: a step that changes something outliving the request is done outside the request's
        memory, with what it keeps copied out first. True if it was translated here."""
        if self.web_outer is None or self.keeping or isinstance(sentence, _COMPOUND) or isinstance(sentence, Teach):
            return False
        if not (_changes(sentence, self.remembering) & (self.web_outer | {" remembered"})):
            return False
        self.text_tool("scope_pause", Kind.YES_NO)
        seen = set()
        for node in _nodes(sentence):
            if isinstance(node, NameRef) and node.name in self.web_locals and node.name not in seen \
                    and node.kind is not None and node.name not in self.maybe:
                seen.add(node.name)
                kept = self.temporary(node.kind)
                self.out.append(ins.Keep(kept, NamedValue(node.name, node.kind)))
                self.out.append(ins.StoreName(node.name, kept))
        self.keeping = True
        try:
            self.sentence(sentence)
        finally:
            self.keeping = False
        self.text_tool("scope_resume", Kind.YES_NO)
        return True


def _nodes(sentence):
    from ..checker.checker import _every_node
    return _every_node(sentence)


def _given_in(steps) -> set[str]:
    """Every name given a value in these steps."""
    from ..checker.checker import _touched_in, _every_node
    found = set(_touched_in(steps))
    for node in _every_node(steps):
        if isinstance(node, (ForEach, ForRange)):
            found.add(node.name)
    return found


def _outer_aliases(steps, outer: set[str]) -> set[str]:
    """For-each names that are items of a list that outlives the request (changing one changes that list)."""
    from ..checker.checker import _every_node
    from ..checker.given import root_of
    found: set[str] = set()
    for node in _every_node(steps):
        root = root_of(node.items) if isinstance(node, ForEach) else None
        if root is not None and root.name in (outer | found):
            found.add(node.name)
    return found


def _changes(sentence, remembering: set) -> set[str]:
    """The names a step changes, including through the sentences it uses (and ' remembered' for 'remember')."""
    from ..checker.checker import _every_node, _touched_in
    from ..checker.given import changed_by_calls, root_of
    found = set(_touched_in([sentence]))
    for name, _, _, _ in changed_by_calls(sentence):
        found.add(name)
    for node in _every_node(sentence):
        if isinstance(node, Call) and node.name in remembering:
            found.add(" remembered")
        elif isinstance(node, Send):
            root = root_of(node.channel)
            if root is not None:
                found.add(root.name)
        elif isinstance(node, (Remember, Forget)):
            found.add(" remembered")
    return found


def remembering_sentences(sentences) -> set[str]:
    """The taught sentences that 'remember' something, themselves or through sentences they use."""
    from ..checker.checker import _every_node
    from ..checker.given import every_teach
    teaches = list(every_teach(sentences))
    found: set[str] = set()
    changed = True
    while changed:
        changed = False
        for teach in teaches:
            if teach.name in found:
                continue
            for node in _every_node(teach.body):
                if isinstance(node, (Remember, Forget)) or (isinstance(node, Call) and node.name in found):
                    found.add(teach.name)
                    changed = True
                    break
    return found

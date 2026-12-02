"""Reader, the web pillar: building its sentences (see patterns/core.patterns: 'serve', 'request', 'reply',
'website'), and reading a page file ('reply with the page rooms.html') into its parts: text, values to fill in, and
loops and choices, all read as Alankar.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..errors import AlankarError
from .lexer import SourceLine, TokenKind, read_line
from .tree import (LiveEvent, OpenLive, Reply, SendEveryone, ServeWebsite, StopWebsite, TemplateChoice,
                   TemplateLoop, WebEvent)


def _words(line: SourceLine) -> list[str]:
    return [t.value for t in line.tokens if t.kind is TokenKind.WORD]


def _file(captured) -> tuple[str, tuple[int, int]]:
    tokens = captured["file"]
    token = tokens[0]
    written = "".join(t.text for t in tokens) if token.kind is TokenKind.WORD else token.value
    return written, (tokens[0].span[0], tokens[-1].span[1])


def _address(captured, line: SourceLine) -> str:
    """An address as written: /orders or "/orders" (it must start with /)."""
    tokens = captured["value"]
    span = (tokens[0].span[0], tokens[-1].span[1])
    if len(tokens) != 1 or tokens[0].kind is not TokenKind.TEXT:
        raise AlankarError(f"'{line.text_at(span)}' isn't an address of the website.", at=line,
                           why="An address is written as it is, starting with /: /orders, or / for the front page.",
                           fix="Write the address, for example /orders.", span=span)
    path = tokens[0].value
    if not path.startswith("/") or any(c in path for c in "?# "):
        raise AlankarError(f"'{path}' isn't an address of the website.", at=line,
                           why="An address starts with / and has no spaces, ? or # in it: /orders, /rooms/list. "
                               "What comes after a ? (/rooms?night=3) is read with \"the form's night\".",
                           fix="Write the address, for example /orders.", span=span)
    return path


def build_serve(line: SourceLine, captured, patterns) -> ServeWebsite:
    from .values import read_value
    folder = _file(captured)[0] if "file" in captured else None
    everyone = _words(line)[-3:] == ["the", "whole", "network"]
    return ServeWebsite(line, read_value(captured["value"], line), folder, everyone)


def build_request(line: SourceLine, captured, patterns) -> WebEvent:
    method = "POST" if _words(line)[2] == "sends" else "GET"
    return WebEvent(line, method, _address(captured, line))


def build_reply(line: SourceLine, captured, patterns) -> Reply:
    from .values import read_value
    words = _words(line)
    if words[1] == "by":
        return Reply(line, "go", read_value(captured["value"], line))
    if words[1:4] in (["with", "the", "page"], ["with", "the", "file"]) and "file" in captured:
        written, span = _file(captured)
        return Reply(line, words[3], file=written, file_span=span)
    status = read_value(captured["value2"], line) if "value2" in captured else None
    return Reply(line, "value", read_value(captured["value"], line), status)


def build_website(line: SourceLine, captured, patterns) -> StopWebsite:
    return StopWebsite(line)


def build_live(line: SourceLine, captured, patterns):
    from .values import read_value
    words = _words(line)
    if words[0] == "open":
        [name] = captured["name"]
        return OpenLive(line, read_value(captured["value"], line), name.value, name.span)
    if words[0] == "send":
        return SendEveryone(line, read_value(captured["value"], line),
                            _address({"value": captured["value2"]}, line))
    if "name" in captured:  # when a message arrives from chat:
        [name] = captured["name"]
        return LiveEvent(line, name.value, name.span)
    return WebEvent(line, "LIVE", _address(captured, line))  # when a message arrives at /chat:


# --- A page file ---------------------------------------------------------------------------------------------------

_PLACE = re.compile(r"\{\{(.*?)\}\}", re.S)


def read_page(path: Path, written: str) -> list:
    """A page file's parts: text as it is, values to fill in ({{ guest's name }}), loops ({{ for each room in rooms
    }} ... {{ end }}) and choices ({{ if ... }} ... {{ otherwise }} ... {{ end }}). A mistake in it names the file
    and its line."""
    from .values import read_value
    text = path.read_text(encoding="utf-8-sig")
    top: list = []
    open_: list[tuple[object, list, SourceLine]] = []  # (the loop or choice, the parts being filled, its line)
    parts = top
    at = 0

    def line_of(index: int, inside: str) -> SourceLine:
        number = text.count("\n", 0, index) + 1
        raw = " ".join(inside.split())
        try:
            made = read_line(number, raw)
        except AlankarError as mistake:
            mistake.file = written
            raise
        if made is None:
            made = SourceLine(number, 0, raw, [], raw)
        made.file = written
        return made

    def mistake(message: str, line: SourceLine, fix: str) -> AlankarError:
        return AlankarError(message, at=line, why="In a page, {{ ... }} holds an Alankar value to fill in, or "
                                                  "'for each ... in ...', 'if ...', 'otherwise' or 'end'.", fix=fix)

    for found in _PLACE.finditer(text):
        if found.start() > at:
            parts.append(text[at:found.start()])
        at = found.end()
        line = line_of(found.start(), found.group(1))
        words = [t.value if t.kind is TokenKind.WORD else None for t in line.tokens]
        if not line.tokens:
            raise mistake("This {{ }} has nothing in it.", line, "Put a value in it, or take it out.")
        if words[:2] == ["for", "each"] and len(line.tokens) >= 5 and words[3] == "in" \
                and line.tokens[2].kind is TokenKind.WORD:
            loop = TemplateLoop(line.tokens[2].value, read_value(line.tokens[4:], line), [])
            loop.line = line
            parts.append(loop)
            open_.append((loop, parts, line))
            parts = loop.parts
        elif words[0] == "if" and len(line.tokens) > 1:
            choice = TemplateChoice(read_value(line.tokens[1:], line), [], [])
            choice.line = line
            parts.append(choice)
            open_.append((choice, parts, line))
            parts = choice.parts
        elif words == ["otherwise"]:
            if not open_ or not isinstance(open_[-1][0], TemplateChoice) or parts is open_[-1][0].otherwise:
                raise mistake("This {{ otherwise }} has no {{ if ... }} before it.", line,
                              "Put {{ if ... }} before it, or take it out.")
            parts = open_[-1][0].otherwise
        elif words == ["end"]:
            if not open_:
                raise mistake("This {{ end }} has no {{ for each ... }} or {{ if ... }} before it.", line,
                              "Take it out, or add what it ends.")
            _, parts, _ = open_.pop()
        else:
            value = read_value(line.tokens, line)
            value.page_line = line
            parts.append(value)
    if at < len(text):
        parts.append(text[at:])
    if open_:
        what, _, line = open_[-1]
        raise mistake(f"This {{{{ {line.text} }}}} has no {{{{ end }}}}.", line,
                      "Add {{ end }} where the repeated (or chosen) part of the page ends.")
    return top


BUILDERS = {
    "serve": build_serve,
    "request": build_request,
    "reply": build_reply,
    "website": build_website,
    "live": build_live,
}

"""The web pillar's values: what a request sent (the form's fields, the request itself), as kinds the program holds
but can't change, and finding where a program uses the pillar."""

from __future__ import annotations

from ...kinds import OutsideKind
from ..outside import register_text

FORM = OutsideKind("form", "a form")            # the form's guest: what was sent, as text ("" if it wasn't)
REQUEST = OutsideKind("request", "a request")   # request's method, path, body
REQUEST_FIELDS = {"method": 0, "path": 1, "body": 2}
LIVE = OutsideKind("live connection", "a live connection")  # chat: 'send "hi" to chat', 'close chat'
LIVE_EVENT = 1048576  # (what a window's loop is woken with for a message: web_bridge.c and page_web.js too)

register_text("form", "alkw_form_text")
register_text("request", "alkw_request_text")
register_text("live connection", "alkw_live_text")


def serves_a_website(sentences) -> bool:
    from ...reader.tree import ServeWebsite
    return any(isinstance(s, ServeWebsite) for s in sentences)


def opens_live_connections(sentences) -> bool:
    """A program that opens live connections, or sends to pages ('send booking to the page at ...'): both use the
    web bridge (WinHTTP)."""
    from ...checker.checker import _every_node
    from ...reader.tree import GetPage, OpenLive
    return any(isinstance(node, OpenLive) or (isinstance(node, GetPage) and node.sending is not None)
               for node in _every_node(sentences))

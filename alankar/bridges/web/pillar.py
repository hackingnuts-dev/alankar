"""The web pillar's values: what a request sent (the form's fields, the request itself), as kinds the program holds
but can't change, and finding where a program uses the pillar."""

from __future__ import annotations

from ...kinds import OutsideKind
from ..outside import register_text

FORM = OutsideKind("form", "a form")            # the form's guest: what was sent, as text ("" if it wasn't)
REQUEST = OutsideKind("request", "a request")   # request's method, path, body
REQUEST_FIELDS = {"method": 0, "path": 1, "body": 2}

register_text("form", "alkw_form_text")
register_text("request", "alkw_request_text")


def serves_a_website(sentences) -> bool:
    from ...reader.tree import ServeWebsite
    return any(isinstance(s, ServeWebsite) for s in sentences)

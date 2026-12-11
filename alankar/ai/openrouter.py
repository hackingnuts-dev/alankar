"""A small OpenRouter client, using only the standard library.

The key is read from the OPENROUTER_API_KEY environment variable and is
never written anywhere else.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

from ..https_trust import https_context

URL = "https://openrouter.ai/api/v1/chat/completions"
# nvidia/nemotron-3-super-120b-a12b:free was withdrawn as a free model (Nov 2026);
# this is its free successor. Override with ALANKAR_AI_MODEL or `--model`.
FREE_MODEL = "nvidia/nemotron-3.5-super-vl:free"
DEFAULT_MODEL = os.environ.get("ALANKAR_AI_MODEL", "").strip() or FREE_MODEL
KEY_VARIABLE = "OPENROUTER_API_KEY"


class AIError(Exception):
    """A problem talking to the AI (no key, no network, a refusal), not a mistake in a program."""


def api_key() -> str:
    key = os.environ.get(KEY_VARIABLE, "").strip()
    if not key:
        raise AIError(f"I can't find your OpenRouter key. Put it in the {KEY_VARIABLE} environment variable, "
                      "then open a new terminal (or restart VS Code) and try again.")
    return key


def chat(messages: list[dict], model: str = DEFAULT_MODEL, *, timeout: float = 180, retries: int = 2) -> str:
    """Send a conversation, return the AI's reply as plain text."""
    body = json.dumps({"model": model, "messages": messages, "temperature": 0.2}).encode("utf-8")
    request = urllib.request.Request(URL, data=body, method="POST", headers={
        "Authorization": f"Bearer {api_key()}",
        "Content-Type": "application/json",
        "X-Title": "Alankar",
    })
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=https_context()) as response:
                reply = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as problem:
            detail = _error_detail(problem)
            if problem.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            if problem.code == 401:
                raise AIError(f"OpenRouter didn't accept the key in {KEY_VARIABLE}. Check it is correct.") from None
            if problem.code == 429:
                raise AIError(f"The free AI model is busy right now (too many requests). Wait a minute and try again. {detail}") from None
            raise AIError(f"OpenRouter said no ({problem.code}). {detail}") from None
        except (urllib.error.URLError, TimeoutError) as problem:
            if attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            reason = getattr(problem, "reason", problem)
            raise AIError(f"I couldn't reach OpenRouter: {reason}. Check your internet connection.") from None

    if "error" in reply:
        raise AIError(f"OpenRouter reported a problem: {reply['error'].get('message', reply['error'])}")
    try:
        text = reply["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise AIError("OpenRouter sent back an answer I couldn't understand.") from None
    # Some reasoning models put their thinking in the answer itself.
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _error_detail(problem: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(problem.read().decode("utf-8"))
        return str(data.get("error", {}).get("message", "")).strip()
    except Exception:
        return ""

"""The AIs that can write a program for Alankar Studio's "Ask AI": Claude (Anthropic) and OpenRouter, with the
person's own key, and Ollama and LM Studio, models that run on this computer, free, with no key and nothing sent
out. Only the standard library: no new packages in a release.

Prices are a small dated table (PRICES_DATE), so Studio can show a rough cost before anything is sent; only the
models in it are offered for the providers that charge. Local models are free.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..https_trust import https_context
from .openrouter import AIError

PRICES_DATE = "2026-12-10"   # (Anthropic's price list and OpenRouter's public model list, read that day)
ANTHROPIC_VERSION = "2026-10-21"
CHARACTERS_PER_TOKEN = 4.0     # (a rough rule for English text: the estimate is rough, and says so)
OUT_TOKENS = 8000              # the most the AI may write in one answer (its thinking counts too, where billed)
ATTEMPTS = 3                   # the program, then up to two rounds of fixing what the checker found
LOCAL_ATTEMPTS = 5             # on this computer (free, and the short guide): two more rounds of fixing
CLOUD_SECONDS = 180            # how long to wait for an answer from Claude or OpenRouter (Stop ends it any time)
LOCAL_OUT_TOKENS = 16000       # on this computer (free): room for a thinking model's thinking, then the program
LOCAL_SECONDS = 600           # a model on this computer may think for a long time first
LOCAL_CONTEXT = 65536          # Ollama: room for the guide (short: about 8,000 tokens; full: 45,000) and the answer
TEST_URL = "ALANKAR_AI_TEST_URL"   # (tests: a fake server on this computer, in place of the provider's address)


@dataclass(frozen=True)
class Provider:
    name: str                  # as Studio shows it
    url: str
    needs_key: bool
    models: dict = field(default_factory=dict)   # model -> (dollars per million tokens in, out); empty: local
    default: str = ""

    @property
    def local(self) -> bool:
        return not self.needs_key


PROVIDERS = {
    "claude": Provider("Claude (Anthropic)", "https://api.anthropic.com/v1/messages", True, {
        "claude-opus-5-5": (4.00, 20.00),
        "claude-sonnet-5-5": (2.00, 10.00),
        "claude-haiku-5-5": (0.10, 0.50),
    }, "claude-sonnet-5-5"),
    "openrouter": Provider("OpenRouter", "https://openrouter.ai/api/v1/chat/completions", True, {
        "nvidia/nemotron-3.5-super-vl:free": (0.0, 0.0),
        "anthropic/claude-sonnet-5.5": (2.00, 10.00),
        "anthropic/claude-opus-5.5": (4.00, 20.00),
        "anthropic/claude-haiku-5.5": (0.10, 0.50),
        "google/gemini-3.8-flash": (0.825, 4.125),
        "deepseek/deepseek-v4.1-flash": (0.12, 0.48),
    }, "nvidia/nemotron-3.5-super-vl:free"),
    "ollama": Provider("Ollama (free, on this computer)", "http://127.0.0.1:11434/api/chat", False),
    "lmstudio": Provider("LM Studio (free, on this computer)", "http://127.0.0.1:1234/v1/chat/completions", False),
}


def provider(name: str) -> Provider:
    try:
        return PROVIDERS[name]
    except KeyError:
        raise AIError(f"There is no AI called '{name}' here: choose one of " + ", ".join(PROVIDERS) + ".") from None


def address(name: str, path: str | None = None) -> str:
    """Where to send a request: the provider's own address, or, for tests, a server on this computer."""
    url = provider(name).url
    test = os.environ.get(TEST_URL, "").strip()
    if test:
        if urlsplit(test).hostname not in ("127.0.0.1", "localhost"):   # (a key is only ever sent to its provider)
            raise AIError(f"{TEST_URL} may only point at this computer.")
        url = test.rstrip("/") + urlsplit(url).path
    if path is not None:
        url = url[: len(url) - len(urlsplit(url).path)] + path
    return url


# --- what it may cost ---------------------------------------------------------------------------------------------

def estimate(name: str, model: str, description: str, guide_characters: int, pictures: list | None = None) -> dict:
    """A rough cost, shown before anything is sent: the tokens in (the language guide, the request and any
    pictures), an answer of up to OUT_TOKENS, for one try ('about') and for every try ('at most': each fix sends the
    conversation again, pictures and all)."""
    from . import pictures as seen
    chosen = provider(name)
    pictures = pictures or []
    picture_tokens = seen.tokens(pictures)
    tokens_in = round((guide_characters + len(description) + 200) / CHARACTERS_PER_TOKEN) + picture_tokens
    with_pictures = (f" With {seen.said(pictures)} (about {picture_tokens:,} tokens; the longest side at most "
                     f"{seen.edge(name)} pixels)." if pictures else "")
    if chosen.local:
        return {"provider": chosen.name, "model": model, "free": True, "tokens_in": tokens_in,
                "pictures": len(pictures), "picture_tokens": picture_tokens,
                "text": f"{chosen.name}: {model or 'the model loaded there'}. Free: it runs on this computer, and "
                        "nothing is sent out." + with_pictures}
    if model not in chosen.models:
        raise AIError(f"{chosen.name} has no price here for '{model}': choose one of "
                      + ", ".join(chosen.models) + ".")
    price_in, price_out = chosen.models[model]
    one = (tokens_in * price_in + OUT_TOKENS * price_out) / 1e6
    every = sum(((tokens_in + attempt * OUT_TOKENS) * price_in + OUT_TOKENS * price_out) / 1e6
                for attempt in range(ATTEMPTS))
    if price_in == price_out == 0:
        text = (f"{chosen.name}: {model}. Free model (prices of {PRICES_DATE}); your key is still sent to OpenRouter."
                + with_pictures)
    else:
        text = (f"{chosen.name}: {model}. Rough cost: up to {dollars(one)} for one try, at most {dollars(every)} "
                f"if it needs {ATTEMPTS} tries (about {tokens_in:,} tokens in, up to {OUT_TOKENS:,} out each; "
                f"prices of {PRICES_DATE})." + with_pictures)
    return {"provider": chosen.name, "model": model, "free": price_in == price_out == 0, "tokens_in": tokens_in,
            "pictures": len(pictures), "picture_tokens": picture_tokens,
            "one": round(one, 4), "at_most": round(every, 4), "prices_date": PRICES_DATE, "text": text}


def dollars(amount: float) -> str:
    return f"${amount:.2f}" if amount >= 0.1 else f"${amount:.3f}" if amount >= 0.001 else "under $0.001"


# --- asking -------------------------------------------------------------------------------------------------------

def chat(name: str, model: str, messages: list[dict], key: str | None = None) -> str:
    """Send the conversation (a system message first), return the AI's answer as plain text."""
    chosen = provider(name)
    if chosen.needs_key and not key:
        raise AIError(f"No key is saved for {chosen.name}. Open AI > AI settings, paste your key and press Save key.")
    # (a message may carry pictures (alankar/ai/pictures.py): put into this provider's own form here)
    from .pictures import content
    messages = [{"role": m["role"], **content(name, m["content"], m["pictures"])} if m.get("pictures") else m
                for m in messages]
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    talk = [m for m in messages if m["role"] != "system"]
    if name == "claude":
        body = {"model": model, "max_tokens": OUT_TOKENS, "system": system, "messages": talk}
        headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    elif name == "ollama":
        body = {"model": model, "messages": messages, "stream": False, "options": {"num_ctx": LOCAL_CONTEXT}}
        headers = {}
    else:   # (OpenRouter and LM Studio: the OpenAI-style chat)
        body = {"model": model, "messages": messages, "max_tokens": LOCAL_OUT_TOKENS if chosen.local else OUT_TOKENS}
        headers = {"Authorization": f"Bearer {key}", "X-Title": "Alankar Studio"} if key else {}
    reply = _post(name, address(name), body, headers, LOCAL_SECONDS if chosen.local else CLOUD_SECONDS)
    try:
        if name == "claude":
            if reply.get("stop_reason") == "refusal":
                raise AIError("Claude declined to write this program. Try describing it another way.")
            text = "".join(block.get("text", "") for block in reply["content"] if block.get("type") == "text")
        elif name == "ollama":
            text = reply["message"]["content"]
        else:
            if "error" in reply:
                raise AIError(f"{chosen.name} reported a problem: {_said(reply)}")
            text = reply["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise AIError(f"{chosen.name} sent back an answer Studio couldn't understand.") from None
    return final_answer(text, chosen.name)


def final_answer(text: str, who: str = "The AI") -> str:
    """The answer without a reasoning model's thinking (<think>...</think>): only what comes after it is used.
    (Some chat templates write the opening <think> themselves, so only the closing tag arrives.) Thinking that was
    cut off before it ended has no answer in it at all."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    if "<think>" in text:
        before = text.split("<think>", 1)[0]
        if not before.strip():
            raise AIError(f"{who} was still thinking when its answer ran out, so there's no program in it. "
                          f"Ask again, or for something smaller.")
        text = before
    return text.strip()


def local_models(name: str) -> list[str]:
    """The models Ollama or LM Studio has (asked on this computer only)."""
    chosen = provider(name)
    if not chosen.local:
        return list(chosen.models)
    path = "/api/tags" if name == "ollama" else "/v1/models"
    reply = _get(name, address(name, path))
    if name == "ollama":
        return [m["name"] for m in reply.get("models", [])]
    return [m["id"] for m in reply.get("data", []) if "embed" not in m["id"].lower()]


def _post(name: str, url: str, body: dict, headers: dict, seconds: float) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", **headers})
    return _send(name, request, seconds, body.get("model", ""))


def _get(name: str, url: str) -> dict:
    return _send(name, urllib.request.Request(url, method="GET"), 10, "")


def _send(name: str, request: urllib.request.Request, seconds: float, model: str) -> dict:
    chosen = provider(name)
    try:
        with urllib.request.urlopen(request, timeout=seconds, context=https_context()) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as problem:
        raise AIError(_plainly(name, problem.code, _error_text(problem), model)) from None
    except (urllib.error.URLError, ConnectionError) as problem:
        reason = getattr(problem, "reason", problem)
        if chosen.local:
            raise AIError(f"{chosen.name} isn't answering on this computer. Start it (and, in LM Studio, its "
                          "server), then try again.") from None
        raise AIError(f"Studio couldn't reach {chosen.name} ({reason}). Are you connected to the internet?") from None
    except TimeoutError:
        raise AIError(f"{chosen.name} didn't answer within {int(seconds)} seconds. Try again, or choose a faster "
                      "model.") from None
    except (ValueError, UnicodeDecodeError):
        raise AIError(f"{chosen.name} sent back an answer Studio couldn't understand.") from None


def _error_text(problem: urllib.error.HTTPError) -> str:
    try:
        return _said(json.loads(problem.read().decode("utf-8")))
    except Exception:
        return ""


def _said(reply: dict) -> str:
    error = reply.get("error", reply)
    if isinstance(error, dict):
        return str(error.get("message", "")).strip()
    return str(error).strip()


def _plainly(name: str, code: int, said: str, model: str) -> str:
    """An HTTP error in plain words: a bad key, no credit, no such model, busy."""
    chosen = provider(name)
    lower = said.lower()
    if code in (401, 403) and chosen.needs_key:
        return f"{chosen.name} didn't accept the key. Check it in AI > AI settings (paste it again and Save key)."
    if code == 402 or "credit" in lower or "billing" in lower or "balance" in lower:
        return f"Your {chosen.name} account has no credit left for this. Add credit on its website, then try again."
    if code == 404 or "not found" in lower or "does not exist" in lower or "no models loaded" in lower:
        if name == "ollama":
            return f"Ollama doesn't have the model '{model}'. Get it with: ollama pull {model}"
        if name == "lmstudio":
            return f"LM Studio couldn't find the model '{model}'. Download it in LM Studio, then try again."
        return f"{chosen.name} doesn't know the model '{model}'. Choose another in AI > AI settings."
    if code in (429, 529) or "overloaded" in lower or "rate limit" in lower:
        return f"{chosen.name} is busy right now. Wait a minute and try again."
    if "context" in lower and any(word in lower for word in ("length", "window", "too long", "overflow", "size",
                                                                 "n_ctx", "exceed")):
        return (f"The model's memory (its context) is too small for Alankar's language guide: load it with a "
                f"context length of at least {LOCAL_CONTEXT} and try again.")
    return f"{chosen.name} said no ({code}){': ' + said if said else ''}."

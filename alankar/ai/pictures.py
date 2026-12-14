"""Pictures for Ask AI and Fix with AI: screenshots, and a few frames from a short video, which Alankar Studio
(studio/windows/pictures.c) has already made into PNG files no bigger than the model takes (EDGES, the same in
pictures.c). This module says whether the chosen model can see pictures at all (can_see: a model that can't is never
sent them, and the person is told which can), counts them in the rough cost (tokens), and puts them into each
provider's own form (content): Claude's image blocks, OpenRouter's and LM Studio's image_url parts, Ollama's images
list.

Studio writes the pictures to its temporary folder only for one request, lists them in a file (one line each: the
PNG's path, a tab, what it is), and deletes them when the request is done. Nothing here sends anything: the
pictures go with the request only when Studio's Send is pressed.
"""

from __future__ import annotations

import base64
import math
import struct
from dataclasses import dataclass
from pathlib import Path

from .openrouter import AIError

# The longest side a picture is sent at: Claude's advice (a bigger one is shrunk by it anyway, at a cost in time),
# and smaller for a model on this computer, which reads each picture more slowly.
EDGES = {"claude": 1568, "openrouter": 1568, "ollama": 1024, "lmstudio": 1024}
PIXELS_PER_TOKEN = 750   # (Claude's rule for a picture's tokens: its width times its height, over 750)
MOST = 8                 # pictures in one request (a video's frames each count)

# OpenRouter's models that read pictures, of those offered here (from its model list, PRICES_DATE in providers.py).
OPENROUTER_SEES = {"nvidia/nemotron-3.5-super-vl:free", "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5",
                   "anthropic/claude-haiku-5.5", "google/gemini-3.8-flash"}

SUGGESTION = ("To send pictures, choose a model that can see them in AI > AI settings: any Claude model; on "
              "OpenRouter, nvidia/nemotron-3.5-super-vl:free (free) or google/gemini-3.8-flash; or a vision model in "
              "LM Studio or Ollama on this computer (free), such as Qwen3-VL-8B. Or remove the pictures to send "
              "without them.")


@dataclass(frozen=True)
class Picture:
    path: Path
    label: str          # what it is, as the person and the AI see it ("recording.mp4 at 0:04")
    width: int
    height: int
    media_type: str     # "image/png" or "image/jpeg"

    @property
    def tokens(self) -> int:
        return math.ceil(self.width * self.height / PIXELS_PER_TOKEN)

    def data(self) -> str:
        return base64.b64encode(self.path.read_bytes()).decode("ascii")


def size_of(path: Path) -> tuple[int, int, str]:
    """A PNG's or a JPEG's width, height and media type, from its header."""
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        return width, height, "image/png"
    if data[:2] == b"\xff\xd8":
        at = 2
        while at + 9 < len(data):
            if data[at] != 0xFF:
                at += 1
                continue
            marker = data[at + 1]
            if marker in (0xD8, 0x01, 0xFF) or 0xD0 <= marker <= 0xD7:
                at += 1 if marker == 0xFF else 2
                continue
            length = struct.unpack(">H", data[at + 2:at + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):   # (a frame header: its size)
                height, width = struct.unpack(">HH", data[at + 5:at + 9])
                return width, height, "image/jpeg"
            at += 2 + length
    raise AIError(f"{Path(path).name} isn't a PNG or JPEG picture Studio can send.")


def read_list(path: str | Path | None) -> list[Picture]:
    """The pictures Studio wrote: one line each, the PNG's path, a tab, then what it is (UTF-8)."""
    if not path:
        return []
    found = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        file, _, label = line.partition("\t")
        width, height, media_type = size_of(Path(file))
        found.append(Picture(Path(file), label.strip() or Path(file).name, width, height, media_type))
    if len(found) > MOST:
        raise AIError(f"That's {len(found)} pictures: Studio sends at most {MOST} at a time.")
    return found


def tokens(pictures: list[Picture]) -> int:
    return sum(p.tokens for p in pictures)


def said(pictures: list[Picture]) -> str:
    """'2 pictures' or '1 picture'."""
    return f"{len(pictures)} picture{'s' if len(pictures) != 1 else ''}"


# --- which models can see -------------------------------------------------------------------------------------------

def can_see(name: str, model: str) -> tuple[bool, str]:
    """Whether the model reads pictures, and, if not, what to say: pictures are never dropped without a word."""
    from .providers import _get, _post, address
    if name == "claude":
        return True, ""
    if name == "openrouter":
        if model in OPENROUTER_SEES:
            return True, ""
        return False, f"{model} on OpenRouter can't see pictures, as far as Studio knows. {SUGGESTION}"
    if not model:
        raise AIError("Choose a model in AI > AI settings first.")
    if name == "lmstudio":   # (LM Studio's own list says each model's type: "vlm" reads pictures)
        listed = _get(name, address(name, "/api/v0/models")).get("data", [])
        kind = next((m.get("type") for m in listed if m.get("id") == model), None)
        if kind == "vlm":
            return True, ""
        if kind is None:
            return False, (f"LM Studio doesn't list the model '{model}', so Studio can't tell whether it can see "
                           f"pictures. {SUGGESTION}")
        return False, f"{model} (in LM Studio) can't see pictures: it reads only text. {SUGGESTION}"
    # (Ollama says what each model can do)
    shown = _post(name, address(name, "/api/show"), {"model": model}, {}, 10)
    if "vision" in shown.get("capabilities", []):
        return True, ""
    return False, f"{model} (in Ollama) can't see pictures: it reads only text. {SUGGESTION}"


def edge(name: str) -> int:
    return EDGES.get(name, 1024)


# --- in each provider's form ----------------------------------------------------------------------------------------

def introduction(pictures: list[Picture]) -> str:
    """What the AI is told about the pictures, before the request."""
    if not pictures:
        return ""
    lines = [f"The person added {said(pictures)} to show you what they mean (what the program shows now, or what "
             f"they want), in this order:"]
    lines += [f"{i}. {p.label}" for i, p in enumerate(pictures, 1)]
    return "\n".join(lines) + "\n\n"


def content(name: str, text: str, pictures: list[Picture]) -> dict:
    """A user message's fields, with its pictures, in the provider's own form."""
    if not pictures:
        return {"content": text}
    text = introduction(pictures) + text
    if name == "claude":
        return {"content": [{"type": "image", "source": {"type": "base64", "media_type": p.media_type,
                                                         "data": p.data()}} for p in pictures]
                           + [{"type": "text", "text": text}]}
    if name == "ollama":
        return {"content": text, "images": [p.data() for p in pictures]}
    return {"content": [{"type": "text", "text": text}]   # (OpenRouter and LM Studio: the OpenAI-style chat)
                       + [{"type": "image_url", "image_url": {"url": f"data:{p.media_type};base64,{p.data()}"}}
                          for p in pictures]}

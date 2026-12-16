"""Ask AI in Alankar Studio (studio/windows/ask_ai.c, alankar/tools/ask_ai.py, alankar/ai/providers.py and keys.py).

A server on this computer stands in for Claude, OpenRouter, Ollama and LM Studio, so no test needs the internet or a
real key, and none costs anything. The owner's rules, each tested: off by default (nothing is started or sent); keys
only in Windows Credential Manager (never in a file, the registry or the output); the model and a rough cost shown
before Send; what the AI writes is never run; plain words for every error."""

import json
import os
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from alankar.ai import keys, providers
from alankar.ai.openrouter import AIError
from alankar.tools import ask_ai, studio

PROGRAM = 'show "Hello from the AI"\n'
FAKE_KEY = "sk-test-0000-not-a-real-key-9z8y"   # (a made-up key: the tests look for it everywhere it mustn't be)
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Alankar Studio and Credential Manager: Windows")


class FakeAI:
    """Answers as the four providers do. answer: the AI's reply text; status: an HTTP error to give instead."""

    def __init__(self):
        self.seen, self.answer, self.status, self.error = [], f"Here it is:\n```alankar\n{PROGRAM}```", 200, ""
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.seen.append(("GET", self.path, {k.lower(): v for k, v in self.headers.items()}, None))
                if self.path == "/api/tags":
                    self._reply(200, {"models": [{"name": "qwen3-coder:30b"}, {"name": "llama3.2:3b"}]})
                elif self.path == "/api/v0/models":   # (LM Studio's own list: each model's type; "vlm" sees)
                    self._reply(200, {"data": [{"id": "deepseek-r1-0528-qwen3-8b", "type": "llm"},
                                               {"id": "qwen3-vl-8b-instruct", "type": "vlm"},
                                               {"id": "text-embedding-nomic-embed-text-v1.5",
                                                "type": "embeddings"}]})
                else:
                    self._reply(200, {"data": [{"id": "deepseek-r1-0528-qwen3-8b"},
                                               {"id": "text-embedding-nomic-embed-text-v1.5"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                # (header names in lower case: HTTP doesn't mind their case, and urllib capitalises them)
                fake.seen.append(("POST", self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                if fake.status != 200:
                    return self._reply(fake.status, {"error": {"message": fake.error}})
                if self.path == "/api/show":   # (Ollama: what a model can do)
                    return self._reply(200, {"capabilities": ["completion", "vision"] if "vl" in body["model"]
                                             else ["completion"]})
                if self.path == "/v1/messages":
                    return self._reply(200, {"content": [{"type": "thinking", "thinking": ""},
                                                         {"type": "text", "text": fake.answer}],
                                             "stop_reason": "end_turn"})
                if self.path == "/api/chat":
                    return self._reply(200, {"message": {"role": "assistant", "content": fake.answer}})
                self._reply(200, {"choices": [{"message": {"role": "assistant",
                                                           "content": "<think>hmm</think>" + fake.answer}}]})

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def posts(self):
        return [s for s in self.seen if s[0] == "POST"]


@pytest.fixture
def fake_ai(monkeypatch):
    fake = FakeAI()
    monkeypatch.setenv(providers.TEST_URL, fake.url)
    yield fake
    fake.server.shutdown()


@pytest.fixture
def own_keys(monkeypatch):
    """Keys under names of the test's own, removed afterwards: never the person's."""
    monkeypatch.setenv(keys.PREFIX_SETTING, f"Alankar Studio test {uuid.uuid4().hex[:8]}/")
    yield
    for name in providers.PROVIDERS:
        keys.delete(name)


# --- the rough cost, before anything is sent ------------------------------------------------------------------------

def test_the_cost_names_the_model_and_the_price_list_s_date():
    shown = providers.estimate("claude", "claude-sonnet-5-5", "a times table for 7", 180_000)
    assert shown["text"].startswith("Claude (Anthropic): claude-sonnet-5-5. Rough cost: up to $")
    assert providers.PRICES_DATE in shown["text"] and shown["at_most"] > shown["one"] > 0
    # (45,000 tokens in at $2 a million and 8,000 out at $10: about $0.17 for one try)
    assert 0.15 < shown["one"] < 0.2, shown
    assert providers.estimate("ollama", "llama3.2:3b", "x", 180_000)["text"].endswith(
        "Free: it runs on this computer, and nothing is sent out.")
    assert "Free model" in providers.estimate("openrouter", "nvidia/nemotron-3.5-super-vl:free", "x", 1)["text"]
    with pytest.raises(AIError, match="has no price here"):
        providers.estimate("claude", "claude-made-up-9", "x", 1)


def test_a_model_with_spaces_around_it_is_still_known(tmp_path):
    # (found by the screenshots: Windows line ends once left 'claude-sonnet-5-5 ' in AI settings)
    request = tmp_path / "request.txt"
    request.write_text("a times table for 7", encoding="utf-8")
    said = []
    assert ask_ai.main(["estimate", "claude", " claude-sonnet-5-5 \r", str(request)], say=said.append) == 0
    assert json.loads(said[0])["model"] == "claude-sonnet-5-5"


def test_every_paid_model_has_a_price_and_each_provider_a_default():
    for name, chosen in providers.PROVIDERS.items():
        if chosen.needs_key:
            assert chosen.default in chosen.models, name
            assert all(len(p) == 2 and p[0] >= 0 and p[1] >= 0 for p in chosen.models.values())
        else:
            assert chosen.url.startswith("http://127.0.0.1:"), name   # (local: this computer only)


# --- asking each provider, in its own way ---------------------------------------------------------------------------

def test_claude_is_asked_with_the_key_the_api_version_and_no_temperature(fake_ai):
    said = providers.chat("claude", "claude-sonnet-5-5", [{"role": "system", "content": "guide"},
                                                          {"role": "user", "content": "hello"}], FAKE_KEY)
    assert PROGRAM.strip() in said
    _, path, headers, body = fake_ai.posts()[-1]
    assert path == "/v1/messages"
    assert headers["x-api-key"] == FAKE_KEY and headers["anthropic-version"] == providers.ANTHROPIC_VERSION
    assert body["system"] == "guide" and body["messages"] == [{"role": "user", "content": "hello"}]
    assert "temperature" not in body and body["max_tokens"] == providers.OUT_TOKENS


def test_openrouter_lm_studio_and_ollama_are_asked_their_way(fake_ai):
    messages = [{"role": "system", "content": "guide"}, {"role": "user", "content": "hello"}]
    assert "<think>" not in providers.chat("openrouter", "anthropic/claude-sonnet-5.5", messages, FAKE_KEY)
    _, path, headers, body = fake_ai.posts()[-1]
    assert path == "/api/v1/chat/completions" and headers["authorization"] == f"Bearer {FAKE_KEY}"
    providers.chat("lmstudio", "deepseek-r1-0528-qwen3-8b", messages)
    _, path, headers, body = fake_ai.posts()[-1]
    assert path == "/v1/chat/completions" and "authorization" not in headers   # (no key goes to a local model)
    providers.chat("ollama", "llama3.2:3b", messages)
    _, path, _, body = fake_ai.posts()[-1]
    assert path == "/api/chat" and body["stream"] is False and body["options"]["num_ctx"] == providers.LOCAL_CONTEXT


@pytest.mark.parametrize("said, answer", [
    ("<think>first set x...</think>\n```alankar\nshow 1\n```", "```alankar\nshow 1\n```"),
    ("first set x... (the template opened the thinking)\n</think>\n\nshow 1", "show 1"),
    ("<think>a</think>draft<think>b</think>show 2", "draftshow 2"),
    ("show 3", "show 3"),
])
def test_a_thinking_model_s_thinking_never_reaches_the_editor(said, answer):
    assert providers.final_answer(said) == answer


def test_thinking_that_ran_out_is_named_and_nothing_is_written():
    with pytest.raises(AIError, match="still thinking when its answer ran out"):
        providers.final_answer("<think>let me consider the times table, show 7 times")


def test_local_models_are_listed_from_this_computer_and_paid_ones_from_the_table(fake_ai):
    assert providers.local_models("ollama") == ["qwen3-coder:30b", "llama3.2:3b"]
    assert providers.local_models("lmstudio") == ["deepseek-r1-0528-qwen3-8b"]   # (not an embedding model)
    before = len(fake_ai.seen)
    assert providers.local_models("claude") == list(providers.PROVIDERS["claude"].models)
    assert len(fake_ai.seen) == before   # (nothing asked for: the dated table)


@pytest.mark.parametrize("name, status, error, words", [
    ("claude", 401, "invalid x-api-key", "didn't accept the key"),
    ("claude", 400, "Your credit balance is too low", "no credit left"),
    ("openrouter", 402, "Insufficient credits", "no credit left"),
    ("claude", 404, "model: claude-x not found", "doesn't know the model"),
    ("ollama", 404, "model 'llama9' not found", "ollama pull llama9"),
    ("claude", 529, "Overloaded", "busy right now"),
    ("lmstudio", 400, "The prompt is longer than the context length", "context length of at least"),
    # (LM Studio's own words when it loaded a model by itself with a small context, as QwQ-32B was)
    ("lmstudio", 400, "Engine protocol predict request returned 400: request (48553 tokens) exceeds the available "
                      "context size (8192 tokens), try increasing it", "context length of at least"),
])
def test_errors_are_named_plainly(fake_ai, name, status, error, words):
    fake_ai.status, fake_ai.error = status, error
    model = "llama9" if name == "ollama" else "claude-x"
    with pytest.raises(AIError, match=words):
        providers.chat(name, model, [{"role": "user", "content": "hi"}], FAKE_KEY)


def test_a_local_model_that_isn_t_running_is_named(monkeypatch):
    monkeypatch.setenv(providers.TEST_URL, "http://127.0.0.1:9")   # (nothing listens there)
    with pytest.raises(AIError, match="isn't answering on this computer"):
        providers.chat("ollama", "llama3.2:3b", [{"role": "user", "content": "hi"}])


def test_the_test_address_can_only_be_this_computer(monkeypatch):
    monkeypatch.setenv(providers.TEST_URL, "https://example.com")
    with pytest.raises(AIError, match="only point at this computer"):
        providers.address("claude")


# --- keys: Windows Credential Manager only --------------------------------------------------------------------------

@windows_only
def test_a_key_is_kept_in_credential_manager_and_shown_only_in_part(own_keys):
    assert keys.read("claude") is None
    keys.save("claude", FAKE_KEY)
    assert keys.read("claude") == FAKE_KEY
    assert keys.shown(FAKE_KEY) == "sk-...9z8y"
    assert keys.delete("claude") and keys.read("claude") is None


@windows_only
def test_write_reads_the_key_writes_the_program_and_runs_nothing(fake_ai, own_keys, tmp_path, capsys):
    keys.save("claude", FAKE_KEY)
    request, program = tmp_path / "request.txt", tmp_path / "answer.alk"
    request.write_text("say hello", encoding="utf-8")
    said = []
    assert ask_ai.main(["write", "claude", "claude-sonnet-5-5", str(request), str(program)], say=said.append) == 0
    assert program.read_text(encoding="utf-8") == PROGRAM
    assert said[-1] == "Claude (Anthropic) wrote 1 line, and the checker found no mistakes."
    assert fake_ai.posts()[0][2]["x-api-key"] == FAKE_KEY
    assert FAKE_KEY not in "\n".join(said) + capsys.readouterr().out
    assert not list(tmp_path.glob("*.exe"))   # (written, not built or run)


@windows_only
def test_write_without_a_saved_key_says_where_to_put_it(fake_ai, own_keys, tmp_path):
    request = tmp_path / "request.txt"
    request.write_text("say hello", encoding="utf-8")
    said = []
    assert ask_ai.main(["write", "claude", "claude-sonnet-5-5", str(request), str(tmp_path / "a.alk")],
                       say=said.append) == 1
    assert said[-1].startswith("AI: No key is saved for Claude (Anthropic). Open AI > AI settings")
    assert not fake_ai.posts()   # (nothing sent)


def test_a_program_with_mistakes_left_is_written_with_them(fake_ai, tmp_path):
    fake_ai.answer = "```alankar\nshow total plus\n```"
    request = tmp_path / "request.txt"
    request.write_text("add things", encoding="utf-8")
    said = []
    assert ask_ai.main(["write", "lmstudio", "deepseek-r1-0528-qwen3-8b", str(request), str(tmp_path / "a.alk")],
                       say=said.append) == 2
    posts = fake_ai.posts()
    assert len(posts) == providers.LOCAL_ATTEMPTS   # (a model on this computer: asked to fix it, up to its limit)
    assert "mistake is left after 5 tries" in "\n".join(said) and "Line 1:" in "\n".join(said)
    assert (tmp_path / "a.alk").read_text(encoding="utf-8") == "show total plus\n"
    # The short guide, and each round of fixing sends only the latest program and its mistakes.
    guide = posts[0][3]["messages"][0]["content"]
    assert "Worked programs" in guide and len(guide) < 8200 * 4
    assert [len(post[3]["messages"]) for post in posts] == [2, 4, 4, 4, 4]


def test_claude_gets_the_full_guide_and_three_tries_and_the_setting_can_choose(fake_ai, tmp_path, monkeypatch):
    assert not ask_ai._small("claude") and not ask_ai._small("openrouter")
    assert ask_ai._small("lmstudio") and ask_ai._small("ollama")
    monkeypatch.setenv(ask_ai.GUIDE_SETTING, "full")
    assert not ask_ai._small("lmstudio")
    monkeypatch.setenv(ask_ai.GUIDE_SETTING, "short")
    assert ask_ai._small("claude")
    request = tmp_path / "request.txt"
    request.write_text("add things", encoding="utf-8")
    said = []
    assert ask_ai.main(["estimate", "lmstudio", "qwen/qwq-32b", str(request)], say=said.append) == 0
    assert json.loads(said[0])["tokens_in"] < 8200


# --- pictures (alankar/ai/pictures.py; Studio's side: studio/windows/pictures.c) -----------------------------------

def png(path, width, height, colour=(200, 60, 40)):
    """A PNG of one colour, made here (no picture library is needed)."""
    import struct
    import zlib

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
    rows = b"".join(b"\0" + bytes(colour) * width for _ in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return path


def picture_list(tmp_path, *pictures):
    """The list Studio writes: a PNG's path, a tab, what it is."""
    listed = tmp_path / "pictures.txt"
    listed.write_text("".join(f"{p}\t{label}\n" for p, label in pictures), encoding="utf-8")
    return listed


def test_a_picture_s_size_is_read_from_its_header_and_counted_as_claude_counts_it(tmp_path):
    from alankar.ai import pictures
    assert pictures.size_of(png(tmp_path / "a.png", 1568, 882)) == (1568, 882, "image/png")
    # (a JPEG: its start, a JFIF part, then the frame header with the size)
    jpeg = tmp_path / "b.jpg"
    jpeg.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
                     b"\xff\xc0\x00\x11\x08\x01\xe0\x02\x80\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01\xff\xd9")
    assert pictures.size_of(jpeg) == (640, 480, "image/jpeg")
    (tmp_path / "c.txt").write_text("not a picture")
    with pytest.raises(AIError, match="isn't a PNG or JPEG"):
        pictures.size_of(tmp_path / "c.txt")
    found = pictures.read_list(picture_list(tmp_path, (tmp_path / "a.png", "game-at-2s.png"),
                                            (jpeg, "recording.mp4 at 0:04 (video frame 2 of 4)")))
    assert [p.label for p in found] == ["game-at-2s.png", "recording.mp4 at 0:04 (video frame 2 of 4)"]
    assert found[0].tokens == 1844   # (1568 by 882 over 750, rounded up)
    too_many = picture_list(tmp_path, *[(tmp_path / "a.png", str(i)) for i in range(pictures.MOST + 1)])
    with pytest.raises(AIError, match="at most 8"):
        pictures.read_list(too_many)


def test_the_cost_shown_includes_the_pictures(tmp_path):
    from alankar.ai import pictures
    found = pictures.read_list(picture_list(tmp_path, (png(tmp_path / "a.png", 1568, 882), "game-at-2s.png")))
    without = providers.estimate("claude", "claude-sonnet-5-5", "make the player jump higher", 180_000)
    shown = providers.estimate("claude", "claude-sonnet-5-5", "make the player jump higher", 180_000, found)
    assert shown["tokens_in"] == without["tokens_in"] + 1844 and shown["one"] > without["one"]
    assert shown["text"].endswith("With 1 picture (about 1,844 tokens; the longest side at most 1568 pixels).")
    local = providers.estimate("lmstudio", "qwen3-vl-8b-instruct", "x", 1, found)
    assert "Free: it runs on this computer" in local["text"] and "1024 pixels" in local["text"]


def test_pictures_go_to_each_provider_in_its_own_form(fake_ai, tmp_path):
    from alankar.ai import pictures
    found = pictures.read_list(picture_list(tmp_path, (png(tmp_path / "a.png", 16, 9), "game-at-2s.png")))
    data = found[0].data()
    messages = [{"role": "system", "content": "guide"},
                {"role": "user", "content": "make it jump higher", "pictures": found}]
    providers.chat("claude", "claude-sonnet-5-5", messages, FAKE_KEY)
    sent = fake_ai.posts()[-1][3]["messages"][0]["content"]
    assert sent[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}
    assert sent[1]["type"] == "text" and sent[1]["text"].endswith("1. game-at-2s.png\n\nmake it jump higher")
    providers.chat("lmstudio", "qwen3-vl-8b-instruct", messages)
    sent = fake_ai.posts()[-1][3]["messages"][1]["content"]
    assert sent[0]["type"] == "text" and sent[1] == {"type": "image_url",
                                                     "image_url": {"url": "data:image/png;base64," + data}}
    providers.chat("ollama", "qwen2.5vl:7b", messages)
    sent = fake_ai.posts()[-1][3]["messages"][1]
    assert sent["images"] == [data] and sent["content"].endswith("make it jump higher")
    assert "pictures" not in json.dumps(fake_ai.posts()[-1][3])   # (only the provider's own form is sent)


@pytest.mark.parametrize("name, model, sees", [
    ("claude", "claude-haiku-5-5", True),
    ("openrouter", "nvidia/nemotron-3.5-super-vl:free", True),
    ("openrouter", "deepseek/deepseek-v4.1-flash", False),
    ("lmstudio", "qwen3-vl-8b-instruct", True),
    ("lmstudio", "deepseek-r1-0528-qwen3-8b", False),
    ("lmstudio", "a-model-it-hasn-t-got", False),
    ("ollama", "qwen2.5vl:7b", True),
    ("ollama", "llama3.2:3b", False),
])
def test_whether_a_model_can_see_pictures(fake_ai, name, model, sees):
    from alankar.ai import pictures
    found, why = pictures.can_see(name, model)
    assert found == sees and (why == "" if sees else "Qwen3-VL-8B" in why and "any Claude model" in why)


def test_a_model_that_can_t_see_is_never_sent_the_pictures_and_says_which_can(fake_ai, tmp_path):
    listed = picture_list(tmp_path, (png(tmp_path / "a.png", 64, 36), "game-at-2s.png"))
    request = tmp_path / "request.txt"
    request.write_text("make the player jump higher", encoding="utf-8")
    for words in (["estimate", "lmstudio", "deepseek-r1-0528-qwen3-8b", str(request)],
                  ["write", "lmstudio", "deepseek-r1-0528-qwen3-8b", str(request), str(tmp_path / "a.alk")]):
        said = []
        assert ask_ai.main(words + ["--pictures", str(listed)], say=said.append) == ask_ai.BLIND
        assert said[-1].startswith("AI: deepseek-r1-0528-qwen3-8b (in LM Studio) can't see pictures")
        assert "LM Studio or Ollama on this computer (free), such as Qwen3-VL-8B" in said[-1]
    assert not fake_ai.posts() and not (tmp_path / "a.alk").exists()   # (only asked what it can do: nothing sent)
    said = []   # (without the pictures, the same model is asked as before)
    assert ask_ai.main(["estimate", "lmstudio", "deepseek-r1-0528-qwen3-8b", str(request)], say=said.append) == 0


def test_the_pictures_go_with_every_try(fake_ai, tmp_path):
    fake_ai.answer = "```alankar\nshow total plus\n```"
    listed = picture_list(tmp_path, (png(tmp_path / "a.png", 64, 36), "game-at-2s.png"),
                          (png(tmp_path / "b.png", 64, 36, (0, 0, 255)), "recording.mp4 at 0:04 (video frame 2 of 4)"))
    request = tmp_path / "request.txt"
    request.write_text("a game like these pictures", encoding="utf-8")
    said = []
    assert ask_ai.main(["write", "lmstudio", "qwen3-vl-8b-instruct", str(request), str(tmp_path / "a.alk"),
                        "--pictures", str(listed)], say=said.append) == 2
    assert said[0] == "With 2 pictures: game-at-2s.png, recording.mp4 at 0:04 (video frame 2 of 4)."
    posts = [p for p in fake_ai.posts() if p[1] == "/v1/chat/completions"]
    assert len(posts) == providers.LOCAL_ATTEMPTS
    for post in posts:   # (a small model's rounds start again from the request: the pictures are in each)
        parts = post[3]["messages"][1]["content"]
        assert [p["type"] for p in parts] == ["text", "image_url", "image_url"]


def test_fix_with_only_pictures_and_no_words_still_asks(fake_ai, tmp_path):
    program = tmp_path / "game.alk"
    program.write_text('show "Hello"\n', encoding="utf-8")
    expected, output = tmp_path / "expected.txt", tmp_path / "output.txt"
    expected.write_text("", encoding="utf-8")
    output.write_text("Hello\n", encoding="utf-8")
    listed = picture_list(tmp_path, (png(tmp_path / "a.png", 64, 36), "game-at-2s.png"))
    said = []
    words = ["fix", "lmstudio", "qwen3-vl-8b-instruct", str(program), str(expected), str(output),
             str(tmp_path / "answer.alk"), "--no-run"]
    assert ask_ai.main(words + ["--pictures", str(listed)], say=said.append) == 0
    assert (tmp_path / "answer.alk").read_text(encoding="utf-8") == PROGRAM
    said = []   # (without them, and with nothing said, there is nothing to fix: the AI isn't asked)
    before = len(fake_ai.posts())
    assert ask_ai.main(words, say=said.append) == 3 and len(fake_ai.posts()) == before


# --- in Studio itself -----------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if sys.platform != "win32":
        pytest.skip("Alankar Studio is for Windows for now")
    pytest.importorskip("ziglang")
    return studio.build(tmp_path_factory.mktemp("studio-ai") / studio.EXE, "0.1.1", say=lambda *a: None)


@pytest.fixture
def settings(monkeypatch):
    """Studio's settings under a registry key of the test's own (HKCU\\Software\\Alankar\\StudioTest-...), removed
    afterwards."""
    import winreg
    key = f"Software\\Alankar\\StudioTest-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("ALANKAR_STUDIO_SETTINGS_KEY", key)

    def set_to(on, provider="", model=""):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "AskAI", 0, winreg.REG_DWORD, 1 if on else 0)
            winreg.SetValueEx(k, "AIProvider", 0, winreg.REG_SZ, provider)
            winreg.SetValueEx(k, "AIModel", 0, winreg.REG_SZ, model)

    def values():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                return [winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1])]
        except OSError:
            return []

    set_to.key, set_to.values = key, values
    yield set_to
    for made in (key, "Software\\Alankar"):   # (the parent only if it is empty: Windows won't delete one that isn't)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, made)
        except OSError:
            pass


def ask_in_studio(built, tmp_path, request, program='show "what was there"\n'):
    path, ask, out = tmp_path / "open.alk", tmp_path / "request.txt", tmp_path / "studio.out"
    path.write_text(program, encoding="utf-8")
    ask.write_text(request, encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable}
    subprocess.run([str(built), "--test-ask", str(path), str(ask), str(out)], env=env, timeout=300,
                   stdin=subprocess.DEVNULL)
    seen = out.read_text(encoding="utf-8")
    report = dict(line.split("=", 1) for line in seen.split("\n--- output")[0].splitlines() if "=" in line)
    return seen, report


@windows_only
def test_ask_ai_is_off_until_it_is_turned_on_and_then_sends_nothing(built, tmp_path, fake_ai, settings):
    seen, report = ask_in_studio(built, tmp_path, "say hello")   # (no settings at all: as after installing)
    assert report["ai_on"] == "0" and report["exit"] == "0"
    assert not fake_ai.seen   # (nothing started, nothing sent)
    assert 'show "what was there"' in seen.split("--- editor")[1]
    settings(False, "lmstudio", "deepseek-r1-0528-qwen3-8b")   # (chosen, but still off)
    assert ask_in_studio(built, tmp_path, "say hello")[1]["ai_on"] == "0" and not fake_ai.seen


@windows_only
def test_a_local_model_writes_the_program_into_the_editor_and_nothing_runs(built, tmp_path, fake_ai, settings):
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    seen, report = ask_in_studio(built, tmp_path, "say hello from the AI")
    assert report["cost_shown"].startswith("LM Studio (free, on this computer): deepseek-r1-0528-qwen3-8b. Free")
    assert report["cost_before_send"] == "1" and report["exit"] == "0"
    output, editor = seen.split("--- output")[1].split("--- editor")
    assert "The program is in the editor. Nothing has run" in output
    assert editor.strip() == PROGRAM.strip()   # (no selection: it replaced the whole program)
    assert report["programs_run"] == "0"
    assert [p[1] for p in fake_ai.posts()] == ["/v1/chat/completions"]   # (one question, and the cost cost nothing)


@windows_only
def test_claude_with_a_saved_key_shows_the_cost_first_and_the_key_is_nowhere_else(built, tmp_path, fake_ai, settings,
                                                                                    own_keys):
    key_file, shown = tmp_path / "key.txt", tmp_path / "shown.txt"
    key_file.write_text(FAKE_KEY + "\n", encoding="utf-8")
    done = subprocess.run([str(built), "--test-save-key", "claude", str(key_file), str(shown)], timeout=60,
                          env={**os.environ}, stdin=subprocess.DEVNULL)
    key_file.unlink()
    assert done.returncode == 0
    assert shown.read_text(encoding="utf-8") == "saved=1\nshown=Saved: sk-...9z8y\n"
    assert keys.read("claude") == FAKE_KEY   # (Studio saved it where Alankar reads it)
    settings(True, "claude", "claude-sonnet-5-5")
    seen, report = ask_in_studio(built, tmp_path, "say hello from the AI")
    assert report["cost_shown"].startswith("Claude (Anthropic): claude-sonnet-5-5. Rough cost: up to $")
    assert providers.PRICES_DATE in report["cost_shown"] and report["cost_before_send"] == "1"
    assert fake_ai.posts()[0][2]["x-api-key"] == FAKE_KEY
    assert report["programs_run"] == "0" and seen.split("--- editor")[1].strip() == PROGRAM.strip()
    # (the key: not in what Studio showed, not in its settings, not in any file left in the temporary folder)
    assert FAKE_KEY not in seen
    assert all(FAKE_KEY not in str(value) for _, value, _ in settings.values())
    temp = Path(os.environ.get("TEMP", "."))
    for leftover in list(temp.glob("alankar-studio-*")) + list(tmp_path.rglob("*")):
        if leftover.is_file():
            assert FAKE_KEY.encode() not in leftover.read_bytes(), leftover


@windows_only
def test_a_bad_key_is_named_and_the_editor_is_left_as_it_was(built, tmp_path, fake_ai, settings, own_keys):
    keys.save("claude", FAKE_KEY)
    fake_ai.status, fake_ai.error = 401, "invalid x-api-key"
    settings(True, "claude", "claude-sonnet-5-5")
    seen, report = ask_in_studio(built, tmp_path, "say hello")
    output, editor = seen.split("--- output")[1].split("--- editor")
    assert "didn't accept the key" in output and "Nothing was put in the editor." in output
    assert editor.strip() == 'show "what was there"' and report["programs_run"] == "0"


# --- Fix with AI ----------------------------------------------------------------------------------------------------

FIXED = 'show "Hello from the fixed program"\n'


def fix_in_studio(built, tmp_path, expected, program, run=True):
    path, said, out = tmp_path / "broken.alk", tmp_path / "expected.txt", tmp_path / "studio.out"
    path.write_text(program, encoding="utf-8")
    said.write_text(expected, encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable}
    subprocess.run([str(built), *([] if run else ["--test-no-run"]), "--test-fix", str(path), str(said), str(out)],
                   env=env, timeout=300, stdin=subprocess.DEVNULL)
    seen = out.read_text(encoding="utf-8")
    report = dict(line.split("=", 1) for line in seen.split("\n--- output")[0].splitlines() if "=" in line)
    output, editor = seen.split("--- output")[1].split("--- editor")
    return report, output, editor, path


@windows_only
def test_fix_with_ai_says_each_try_is_test_run_then_fixes_the_whole_program(built, tmp_path, fake_ai, settings):
    fake_ai.answer = f"Fixed:\n```alankar\n{FIXED}```"
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    report, output, editor, path = fix_in_studio(built, tmp_path, "It should greet me.", 'shwo "Hello"\n')
    # (before Send: the model, the cost, and that each try is test-run)
    assert report["cost_shown"].startswith("LM Studio (free, on this computer): deepseek-r1-0528-qwen3-8b. Free")
    assert "test-run for 10 seconds" in report["cost_shown"] and report["cost_before_send"] == "1"
    assert report["exit"] == "0", output
    assert "Fix broken.alk with AI" in output and "runs for 10 seconds without a problem" in output
    assert "The fixed program is in the editor, not saved yet" in output
    assert editor.strip() == FIXED.strip()
    assert path.read_text(encoding="utf-8") == 'shwo "Hello"\n'   # (not saved: Run saves it)
    assert report["programs_run"] == "0"   # (Studio's Run wasn't pressed)
    question = json.dumps(fake_ai.posts()[0][3])
    assert "It should greet me." in question and "shwo" in question


@windows_only
def test_fix_with_ai_with_the_box_unticked_runs_nothing(built, tmp_path, fake_ai, settings):
    fake_ai.answer = f"```alankar\n{FIXED}```"
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    report, output, editor, _ = fix_in_studio(built, tmp_path, "", 'shwo "Hello"\n', run=False)
    assert "Each try is checked, and not run" in report["cost_shown"] and "test-run" not in report["cost_shown"]
    assert report["exit"] == "0", output
    assert "fixed it in 1 try: no mistakes." in output and "runs for 10 seconds" not in output
    assert editor.strip() == FIXED.strip()


@windows_only
def test_fix_with_ai_asks_nothing_when_there_is_nothing_to_fix(built, tmp_path, fake_ai, settings):
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    report, output, editor, _ = fix_in_studio(built, tmp_path, "", 'show "All good"\n')
    assert report["exit"] == "3" and "Nothing to fix" in output and "The program is as it was." in output
    assert editor.strip() == 'show "All good"' and not fake_ai.posts()


@windows_only
def test_fix_with_ai_is_off_until_it_is_turned_on(built, tmp_path, fake_ai, settings):
    report, _, editor, _ = fix_in_studio(built, tmp_path, "", 'shwo "Hello"\n')
    assert report["ai_on"] == "0" and not fake_ai.seen and editor.strip() == 'shwo "Hello"'


def _fix_after_missing_files(built, tmp_path, answer):
    """A game run in Studio whose pictures and a sound are missing, then Fix with AI, answered ANSWER."""
    from alankar.tools.install import raylib_installed
    from test_studio import MISSING_GAME, studio_script, tab_output
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    program = tmp_path / "run.alk"
    program.write_text(MISSING_GAME, encoding="utf-8")
    seen = studio_script(built, tmp_path, f"""open {program}
key f5
wait-done 1
report ran
missing-answer {answer}
key ctrl+shift+k
wait-done 1
report fixed
quit
""", env={"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": "8", "ALANKAR_GAME_STEP": "0.1"})
    return seen, tab_output(seen["fixed"], 1), program


@windows_only
def test_fix_with_ai_offers_to_create_missing_files_without_asking_the_ai(built, tmp_path, fake_ai, settings):
    # (0.1.4: an AI can't make a game's missing pictures and sounds; Studio can, on this computer, for nothing)
    from alankar import assets
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    seen, output, program = _fix_after_missing_files(built, tmp_path, "yes")
    assert "missing_button=1" in seen["ran"]
    assert "[asked to create the missing files (player.png, coin.png, jump.wav): yes]" in seen["fixed"]
    assert "Making placeholders for the files used by run.alk" in output and "Done. Press Run" in output, output
    for name, what in (("player.png", "picture"), ("coin.png", "picture"), ("jump.wav", "sound")):
        assert (tmp_path / name).read_bytes() == assets.data(assets.kind_for(name, what), Path(name).suffix), name
    assert not fake_ai.seen   # (the AI was asked nothing)
    from test_studio import MISSING_GAME
    assert program.read_text(encoding="utf-8") == MISSING_GAME   # (the program itself unchanged)


@windows_only
def test_fix_with_ai_s_missing_files_question_cancelled_does_nothing(built, tmp_path, fake_ai, settings):
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    seen, output, _ = _fix_after_missing_files(built, tmp_path, "cancel")
    assert "[asked to create the missing files (player.png, coin.png, jump.wav): cancel]" in seen["fixed"]
    assert "Making placeholders" not in output and "isn't in your game's folder" in output   # (as it was)
    assert not (tmp_path / "player.png").exists() and not fake_ai.seen


@windows_only
def test_fix_with_ai_s_missing_files_question_answered_no_goes_on_to_the_ai(built, tmp_path, fake_ai, settings):
    settings(False)   # (Ask AI off: Fix with AI goes on, and stops there, saying so)
    seen, _, _ = _fix_after_missing_files(built, tmp_path, "no")
    assert ("[asked to create the missing files (player.png, coin.png, jump.wav): no] [Fix with AI: Ask AI is off, "
            "nothing was sent]") in seen["fixed"]
    assert not (tmp_path / "player.png").exists() and not fake_ai.seen


@windows_only
def test_fix_with_ai_asks_nothing_first_when_no_file_is_missing(built, tmp_path, fake_ai, settings):
    from test_studio import studio_script
    settings(False)
    program = tmp_path / "fine.alk"
    program.write_text('show "Hello"\n', encoding="utf-8")
    seen = studio_script(built, tmp_path, f"open {program}\nkey f5\nwait-done 1\nmissing-answer yes\n"
                                          "key ctrl+shift+k\nreport fixed\nquit\n")
    assert "asked to create the missing files" not in seen["fixed"]
    assert "[Fix with AI: Ask AI is off, nothing was sent]" in seen["fixed"]


# ---- the asking popups fit their text, at each display scaling -----------------------------------------------------

def _ui():
    import ctypes
    from ctypes import wintypes
    user32, gdi32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32")
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    gdi32.CreateFontW.restype = wintypes.HFONT
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    user32.GetDC.restype = wintypes.HDC
    # (handles are 64-bit: every function given one is told so, or ctypes passes a 32-bit int)
    user32.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT),
                                 wintypes.UINT]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.GetDlgItem.restype = wintypes.HWND
    user32.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                ctypes.c_void_p, wintypes.UINT]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    return ctypes, wintypes, user32, gdi32


def _windows_of(pid):
    ctypes, wintypes, user32, _ = _ui()
    found = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            found.append((hwnd, title.value))
        return True
    user32.EnumWindows(PROC(each), 0)
    return found


def _wait_for_window(pid, starts, seconds=60):
    import time
    ends = time.time() + seconds
    while time.time() < ends:
        for hwnd, title in _windows_of(pid):
            if title.startswith(starts):
                return hwnd
        time.sleep(0.2)
    raise TimeoutError(f"no window starting '{starts}' within {seconds} s")


def _text_of(hwnd):
    ctypes, _, user32, _ = _ui()
    n = user32.SendMessageW(hwnd, 0x000E, 0, 0)   # WM_GETTEXTLENGTH
    text = ctypes.create_unicode_buffer(n + 1)
    user32.SendMessageW(hwnd, 0x000D, n + 1, ctypes.addressof(text))   # WM_GETTEXT
    return text.value


def _skip_if_the_screen_can_t_hold(popup, dpi, whole_screen=False):
    """Skips the test, saying why, when this screen is too short for the window at this scaling even at its smallest
    (a CI runner's 1024 by 768 at 150% or 300%; Windows doesn't offer such a scaling on such a screen). Its smallest
    is measured from the window itself: Studio's layout, with every box that gives way at the least it goes down to (a
    multi-line typing box 60 points, the review's diff 120), so a window Studio could have fitted but didn't is no
    skip: it fails. Measured against the work area (the screen less the taskbar), or with whole_screen, against the
    whole screen: Windows lets a window be as tall as that, for a test that checks only what is inside it."""
    ctypes, wintypes, user32, _ = _ui()
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]

    class Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD)]
    screen = Monitor(ctypes.sizeof(Monitor))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(popup, 2), ctypes.byref(screen))
    window, client = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(popup, ctypes.byref(window))
    user32.GetClientRect(popup, ctypes.byref(client))
    scale = lambda points: points * dpi // 96   # noqa: E731
    children, lowest, gives = [], 0, 0
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(child, _):
        children.append(child)
        return True
    user32.EnumChildWindows(popup, PROC(each), 0)
    for child in children:
        kind = ctypes.create_unicode_buffer(32)
        user32.GetClassNameW(child, kind, 32)
        at = wintypes.RECT()
        user32.GetWindowRect(child, ctypes.byref(at))
        user32.MapWindowPoints(None, popup, ctypes.byref(at), 2)
        lowest = max(lowest, at.bottom)
        if kind.value.upper().startswith("RICHEDIT"):   # (the review's diff: down to 120 points, review.c)
            gives += max(0, at.bottom - at.top - scale(120))
        elif kind.value.upper() == "EDIT" and user32.GetWindowLongW(child, -16) & 0x4:   # (ES_MULTILINE: ask_ai.c)
            gives += max(0, at.bottom - at.top - scale(60))
    frame = (window.bottom - window.top) - (client.bottom - client.top)
    smallest = lowest + scale(14) - gives + frame
    room = screen.all if whole_screen else screen.work
    tall = room.bottom - room.top
    if smallest > tall:
        pytest.skip(f"this screen{'' if whole_screen else chr(39) + 's work area'} is {tall} pixels tall, and this "
                    f"window at {dpi * 100 // 96}% needs at least {smallest} even with its boxes at their smallest")


def _what_doesn_t_fit(popup, dpi):
    """Each text in the popup measured with Studio's font at this scaling (Segoe UI, 10 points), from outside
    Studio: the texts that need more room than they have, and the controls outside the popup."""
    ctypes, wintypes, user32, gdi32 = _ui()
    scale = lambda points: points * dpi // 96   # noqa: E731
    font = gdi32.CreateFontW(-(10 * dpi // 72 + (1 if (10 * dpi) % 72 * 2 >= 72 else 0)), 0, 0, 0, 400, 0, 0, 0, 1,
                             0, 0, 5, 0, "Segoe UI")
    dc = user32.GetDC(None)
    was = gdi32.SelectObject(dc, font)
    client = wintypes.RECT()
    user32.GetClientRect(popup, ctypes.byref(client))
    wrong, children = [], []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(child, _):
        children.append(child)
        return True
    user32.EnumChildWindows(popup, PROC(each), 0)
    for child in children:
        kind = ctypes.create_unicode_buffer(32)
        user32.GetClassNameW(child, kind, 32)
        style, text = user32.GetWindowLongW(child, -16), _text_of(child)
        at = wintypes.RECT()
        user32.GetWindowRect(child, ctypes.byref(at))
        user32.MapWindowPoints(None, popup, ctypes.byref(at), 2)
        width, height = at.right - at.left, at.bottom - at.top
        if at.left < 0 or at.top < 0 or at.right > client.right or at.bottom > client.bottom:
            wrong.append(f"outside the popup: {kind.value} '{text[:40]}' at {at.left},{at.top},{at.right},{at.bottom}"
                         f" (the popup is {client.right} by {client.bottom})")
        if not text or kind.value.upper() == "EDIT":
            continue
        room = width
        if kind.value.upper() == "BUTTON" and style & 0xF == 3:   # BS_AUTOCHECKBOX: the box, then the text
            room -= user32.GetSystemMetricsForDpi(71, dpi) + scale(6)   # SM_CXMENUCHECK
        needed = wintypes.RECT(0, 0, room, 0)
        flags = 0x400 | 0x10 | 0x40 | 0x2000   # DT_CALCRECT | DT_WORDBREAK | DT_EXPANDTABS | DT_EDITCONTROL
        if kind.value.upper() == "BUTTON" and style & 0xF in (0, 1):   # a push button: one line, inside its edges
            needed = wintypes.RECT(0, 0, 0, 0)
            user32.DrawTextW(dc, text, -1, ctypes.byref(needed), 0x400 | 0x20)   # DT_CALCRECT | DT_SINGLELINE
            if needed.right > width - scale(8) or needed.bottom > height:
                wrong.append(f"button '{text}' needs {needed.right} by {needed.bottom}, has {width} by {height}")
            continue
        user32.DrawTextW(dc, text, -1, ctypes.byref(needed), flags)
        if needed.bottom > height:
            wrong.append(f"cut off: '{text[:50]}...' needs {needed.bottom} px, has {height}")
    gdi32.SelectObject(dc, was)
    gdi32.DeleteObject(font)
    user32.ReleaseDC(None, dc)
    return wrong


def _capture(hwnd, path):
    """A picture of one window (PrintWindow), as a BMP file."""
    import struct
    ctypes, wintypes, user32, gdi32 = _ui()
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
    gdi32.SelectObject(dc, bitmap)
    user32.PrintWindow(hwnd, dc, 2)
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(dc, bitmap, 0, h, pixels, ctypes.create_string_buffer(info + b"\0" * 16), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    Path(path).write_bytes(struct.pack("<2sIHHI", b"BM", 54 + w * h * 4, 0, 0, 54) + info + pixels.raw)


@windows_only
@pytest.mark.parametrize("dpi", [96, 120, 144, 168, 192])   # 100%, 125%, 150%, 175%, 200%
@pytest.mark.parametrize("which", ["fix", "ask"])
def test_the_asking_popups_fit_their_text_at_each_scaling(built, tmp_path, fake_ai, settings, dpi, which):
    import shutil
    import time
    ctypes, _, user32, _ = _ui()
    aware = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))   # (the screen in real pixels)
    screen = user32.GetSystemMetrics(0)   # SM_CXSCREEN
    user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(aware))
    frame = 2 * (user32.GetSystemMetricsForDpi(32, dpi) + user32.GetSystemMetricsForDpi(92, dpi))   # SM_CXFRAME, padded
    wide = (16 + 588 + 16) * dpi // 96 + frame   # (the popups' width at this scaling, as ask_ai.c lays them out)
    if wide > screen:   # (Windows squeezes a window to the screen; such a small screen isn't used at this scaling)
        pytest.skip(f"this screen is {screen} pixels wide, and the popup at {dpi * 100 // 96}% needs {wide}")
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    path = tmp_path / "a_program_with_a_longer_name_than_most.alk"
    path.write_text('shwo "Hello"\n', encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable, "ALANKAR_STUDIO_TEST_DPI": str(dpi)}
    studio_run = subprocess.Popen([str(built), str(path)], env=env, stdin=subprocess.DEVNULL)
    aware = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))   # (this test's own coordinates: real pixels)
    try:
        main = _wait_for_window(studio_run.pid, path.name)
        user32.PostMessageW(main, 0x0111, 1303 if which == "fix" else 1301, 0)   # WM_COMMAND: AI > Fix / Ask
        popup = _wait_for_window(studio_run.pid, "Fix with AI" if which == "fix" else "Ask AI")
        time.sleep(0.5)
        before = _what_doesn_t_fit(popup, dpi)
        if which == "ask":   # (Ask AI's cost needs a request first)
            words = ctypes.create_unicode_buffer("A game where a frog jumps over logs on a river.")   # (kept: sent)
            user32.SendMessageW(user32.GetDlgItem(popup, 4101), 0x000C, 0, ctypes.addressof(words))
        cost = user32.GetDlgItem(popup, 4102)
        first = _text_of(cost)
        user32.PostMessageW(popup, 0x0111, 4103, 0)   # See the cost
        ends = time.time() + 90
        while _text_of(cost) == first and time.time() < ends:
            time.sleep(0.3)
        assert _text_of(cost) != first, "the cost wasn't shown"
        time.sleep(0.5)
        after = _what_doesn_t_fit(popup, dpi)
        _capture(popup, tmp_path / f"{which}-{dpi}.bmp")
        if os.environ.get("ALANKAR_TEST_SHOTS"):   # (to look at them: a folder to copy the pictures to)
            shutil.copy(tmp_path / f"{which}-{dpi}.bmp", os.environ["ALANKAR_TEST_SHOTS"])
        user32.PostMessageW(popup, 0x0111, 4902, 0)   # Cancel
        assert before == [] and after == [], before + after
    finally:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(aware))
        for hwnd, _ in _windows_of(studio_run.pid):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE
        try:
            studio_run.wait(timeout=20)
        except subprocess.TimeoutExpired:
            studio_run.kill()


# ---- pictures and short videos, in Studio (studio/windows/pictures.c) ----------------------------------------------

GIF_COLOURS = [(0, 0, 0), (220, 40, 40), (40, 200, 60), (40, 80, 230)]


def gif(path, width, height, frames, delay=100):
    """A GIF made here: each frame one of GIF_COLOURS all over (its index), DELAY hundredths of a second each. Its
    picture data is written without compressing (a clear code before every two pixels), which every reader takes."""
    import struct

    def pixels(colour):
        codes, bits, count, out = [], 0, 0, bytearray()
        for i in range(width * height):
            if i % 2 == 0:
                codes.append(4)   # (clear: the table never grows, so every code is 3 bits)
            codes.append(colour)
        codes.append(5)   # (the end)
        for code in codes:
            bits |= code << count
            count += 3
            while count >= 8:
                out.append(bits & 255)
                bits >>= 8
                count -= 8
        if count:
            out.append(bits & 255)
        return b"\x02" + b"".join(bytes([len(out[i:i + 255])]) + out[i:i + 255] for i in range(0, len(out), 255)) \
            + b"\x00"
    data = b"GIF89a" + struct.pack("<HHBBB", width, height, 0x91, 0, 0) + b"".join(bytes(c) for c in GIF_COLOURS)
    for colour in frames:
        data += b"\x21\xf9\x04\x00" + struct.pack("<H", delay) + b"\x00\x00"
        data += b"\x2c" + struct.pack("<HHHHB", 0, 0, width, height, 0) + pixels(colour)
    path.write_bytes(data + b"\x3b")
    return path


def _left_behind():
    """Studio's pictures in the temporary folder (there should be none once it is done)."""
    import tempfile
    temp = Path(tempfile.gettempdir())
    return sorted(temp.glob("alankar-studio-pictures-*")) + sorted(temp.glob("alankar-studio-game-*"))


def _asked_with_pictures(built, tmp_path, files, fix=False, env_more=None, request="Make it like these pictures."):
    listed = tmp_path / "add.txt"
    listed.write_text("".join(f"{f}\n" for f in files), encoding="utf-8")
    path, ask, out = tmp_path / "open.alk", tmp_path / "request.txt", tmp_path / "studio.out"
    path.write_text('shwo "Hello"\n' if fix else 'show "what was there"\n', encoding="utf-8")
    ask.write_text(request, encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable, "ALANKAR_STUDIO_TEST_ADD": str(listed),
           **(env_more or {})}
    subprocess.run([str(built), "--test-fix" if fix else "--test-ask", str(path), str(ask), str(out)], env=env,
                   timeout=300, stdin=subprocess.DEVNULL)
    seen = out.read_text(encoding="utf-8")
    report = dict(line.split("=", 1) for line in seen.split("\n--- output")[0].splitlines() if "=" in line)
    return seen, report


def _sent_pictures(post):
    """The pictures in an OpenAI-style request, as (width, height) from each PNG's header."""
    import base64
    import struct
    found = []
    for message in post[3]["messages"]:
        for part in message["content"] if isinstance(message["content"], list) else []:
            if part["type"] == "image_url":
                data = base64.b64decode(part["image_url"]["url"].split(",", 1)[1])
                assert data[:8] == b"\x89PNG\r\n\x1a\n"
                found.append(struct.unpack(">II", data[16:24]))
    return found


@windows_only
def test_pictures_and_a_video_s_key_frames_go_with_the_request_and_are_not_kept(built, tmp_path, fake_ai, settings):
    settings(True, "lmstudio", "qwen3-vl-8b-instruct")
    before = _left_behind()
    big = png(tmp_path / "screenshot.png", 2400, 1350)   # (made no bigger than LM Studio's 1024 before sending)
    colours = gif(tmp_path / "colours.gif", 64, 36, [0, 1, 1, 1], delay=50)   # (2 s: two different frames)
    clip = Path(__file__).parent / "media" / "clip.mp4"   # (8 s of FFmpeg's moving test picture)
    seen, report = _asked_with_pictures(built, tmp_path, [big, colours, clip])
    assert report["exit"] == "0", seen
    labels = report["pictures_sent"].split(" | ")
    assert labels[:3] == ["screenshot.png", "colours.gif at 0:00 (video frame 1 of 2)",
                          "colours.gif at 0:00 (video frame 2 of 2)"]
    assert labels[3].startswith("clip.mp4 at 0:00 (video frame 1 of ") and 4 <= len(labels) <= 7
    assert f"With {len(labels)} pictures (about " in report["cost_shown"]
    assert "the longest side at most 1024 pixels" in report["cost_shown"]
    asked = [p for p in fake_ai.posts() if p[1] == "/v1/chat/completions"]
    sizes = _sent_pictures(asked[0])
    assert sizes[0] == (1024, 576) and sizes[1:3] == [(64, 36)] * 2 and set(sizes[3:]) == {(160, 120)}
    assert "1. screenshot.png" in json.dumps(asked[0][3])
    assert _left_behind() == before   # (written for the request, and deleted when it was done)


@windows_only
def test_a_model_that_can_t_see_says_so_in_studio_and_nothing_is_sent(built, tmp_path, fake_ai, settings):
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    before = _left_behind()
    seen, report = _asked_with_pictures(built, tmp_path, [png(tmp_path / "screenshot.png", 320, 180)])
    assert report["warning"].startswith("deepseek-r1-0528-qwen3-8b (in LM Studio) can't see pictures")
    assert "such as Qwen3-VL-8B" in report["warning"] and report["cost_shown"] == ""
    assert report["pictures_sent"] == "" and not fake_ai.posts()
    assert 'show "what was there"' in seen.split("--- editor")[1]
    assert _left_behind() == before


@windows_only
def test_what_can_t_be_added_is_said(built, tmp_path, fake_ai, settings):
    settings(True, "lmstudio", "qwen3-vl-8b-instruct")
    long_one = gif(tmp_path / "long.gif", 8, 8, [1, 2], delay=1600)   # (32 seconds)
    (tmp_path / "notes.txt").write_text("not a picture")
    _, report = _asked_with_pictures(built, tmp_path, [long_one])
    assert report["warning"].startswith("long.gif is 32 seconds long: Studio takes videos up to 30 seconds.")
    _, report = _asked_with_pictures(built, tmp_path, [tmp_path / "notes.txt"])
    assert report["warning"].startswith("notes.txt isn't a picture or a video Studio can add")
    nine = [png(tmp_path / f"p{i}.png", 32, 18) for i in range(9)]
    _, report = _asked_with_pictures(built, tmp_path, nine)
    assert report["warning"].startswith("Studio sends at most 8 pictures at a time")


@windows_only
def test_fix_with_ai_can_include_what_the_game_showed(built, tmp_path, fake_ai, settings):
    from alankar.tools.install import raylib_installed
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    fake_ai.answer = "```alankar\ncreate a game window showing \"Run\", 320 by 200\nevery frame:\n" \
                     "    draw a rectangle 20 by 20 in red at 100, 100\n```"
    settings(True, "lmstudio", "qwen3-vl-8b-instruct")
    game = tmp_path / "game.alk"
    before = _left_behind()
    listed, out, said = tmp_path / "add.txt", tmp_path / "studio.out", tmp_path / "said.txt"
    listed.write_text("", encoding="utf-8")
    said.write_text("The red square should be blue.", encoding="utf-8")
    game.write_text('create a game window showing "Run", 320 by 200\nevery frame:\n'
                    '    draw a rectangle 20 by 20 in red at 100, 100\n', encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable, "ALANKAR_STUDIO_TEST_ADD": str(listed),
           "ALANKAR_STUDIO_TEST_GAME_PICTURE": "1"}
    subprocess.run([str(built), "--test-no-run", "--test-fix", str(game), str(said), str(out)], env=env, timeout=300,
                   stdin=subprocess.DEVNULL)
    seen = out.read_text(encoding="utf-8")
    report = dict(line.split("=", 1) for line in seen.split("\n--- output")[0].splitlines() if "=" in line)
    if "OpenGL" in report["warning"]:
        pytest.skip("this computer has no OpenGL 3.3, so a game can't run: " + report["warning"])
    assert report["pictures_sent"] == "what the game showed at the end of a 10-second hidden test run", seen
    asked = [p for p in fake_ai.posts() if p[1] == "/v1/chat/completions"]
    assert _sent_pictures(asked[0]) == [(320, 200)]
    assert _left_behind() == before


def _send_file(user32, popup, kind, path):
    """A test's file, to the open dialog, as if dropped (1) or its picture pasted (2): Studio's own test message."""
    import ctypes
    from ctypes import wintypes

    class Data(ctypes.Structure):
        _fields_ = [("kind", ctypes.c_size_t), ("size", wintypes.DWORD), ("data", ctypes.c_void_p)]
    text = ctypes.create_unicode_buffer(str(path))
    data = Data(kind, ctypes.sizeof(text), ctypes.cast(text, ctypes.c_void_p))
    return user32.SendMessageW(popup, 0x004A, 0, ctypes.addressof(data))   # WM_COPYDATA


def _bmp(path, width, height, colour):
    import struct
    row = bytes((colour[2], colour[1], colour[0])) * width
    row += b"\0" * ((4 - len(row) % 4) % 4)
    data = row * height
    path.write_bytes(struct.pack("<2sIHHI", b"BM", 54 + len(data), 0, 0, 54)
                     + struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(data), 0, 0, 0, 0) + data)
    return path


@windows_only
@pytest.mark.parametrize("which", ["ask", "fix"])
def test_the_previews_show_what_will_be_sent_and_each_cross_removes_one(built, tmp_path, fake_ai, settings, which):
    import shutil
    import time
    ctypes, _, user32, _ = _ui()
    dpi = 144
    scale = lambda points: (points * dpi + 48) // 96   # noqa: E731   (MulDiv, as Studio's scale())
    settings(True, "lmstudio", "qwen3-vl-8b-instruct")
    path = tmp_path / "jumping_game.alk"
    path.write_text('shwo "Hello"\n', encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable, "ALANKAR_STUDIO_TEST_DPI": str(dpi),
           "ALANKAR_STUDIO_TEST_PICTURES": "1"}
    studio_run = subprocess.Popen([str(built), str(path)], env=env, stdin=subprocess.DEVNULL)
    aware = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    shots = os.environ.get("ALANKAR_TEST_SHOTS")
    try:
        main = _wait_for_window(studio_run.pid, path.name)
        user32.PostMessageW(main, 0x0111, 1303 if which == "fix" else 1301, 0)
        popup = _wait_for_window(studio_run.pid, "Fix with AI" if which == "fix" else "Ask AI")
        strip, cost = user32.GetDlgItem(popup, 4107), user32.GetDlgItem(popup, 4102)
        assert _send_file(user32, popup, 1, png(tmp_path / "screenshot.png", 1600, 900, (30, 120, 200)))
        assert _send_file(user32, popup, 2, _bmp(tmp_path / "copied.bmp", 400, 300, (250, 200, 40)))
        assert _send_file(user32, popup, 1, gif(tmp_path / "colours.gif", 64, 36, [0, 1, 2, 3], delay=50))
        assert not _send_file(user32, popup, 1, tmp_path / "missing.mp4")
        labels = _text_of(strip).split(" | ")
        assert labels == ["screenshot.png", "pasted picture 1"] + [
            f"colours.gif at 0:0{s} (video frame {i} of 4)" for i, s in ((1, 0), (2, 0), (3, 1), (4, 1))]
        assert "missing.mp4 couldn't be read as a video" in _text_of(cost)
        _skip_if_the_screen_can_t_hold(popup, dpi, whole_screen=True)   # (what is checked: all of it inside it)
        assert _what_doesn_t_fit(popup, dpi) == []
        # the mouse over the second picture's ✕ (red), then pressed: it is removed
        cross = (scale(112 + 7 + 112) - scale(12), scale(36) + scale(12))   # (pictures.c: cross_rect(1))
        user32.PostMessageW(strip, 0x0200, 0, cross[1] << 16 | cross[0])   # WM_MOUSEMOVE
        time.sleep(0.5)
        _capture(popup, tmp_path / f"{which}-pictures.bmp")
        user32.PostMessageW(strip, 0x0202, 0, cross[1] << 16 | cross[0])   # WM_LBUTTONUP
        time.sleep(0.5)
        assert _text_of(strip).split(" | ")[:2] == ["screenshot.png", "colours.gif at 0:00 (video frame 1 of 4)"]
        if which == "ask":
            words = ctypes.create_unicode_buffer("A game that looks like these pictures.")   # (kept until sent)
            user32.SendMessageW(user32.GetDlgItem(popup, 4101), 0x000C, 0, ctypes.addressof(words))
            assert _text_of(user32.GetDlgItem(popup, 4101)) == words.value
        user32.PostMessageW(popup, 0x0111, 4103, 0)   # See the cost
        ends = time.time() + 90
        while "With 5 pictures" not in _text_of(cost) and time.time() < ends:
            time.sleep(0.3)
        assert "With 5 pictures" in _text_of(cost), _text_of(cost)
        time.sleep(0.5)
        assert _what_doesn_t_fit(popup, dpi) == []
        _capture(popup, tmp_path / f"{which}-cost.bmp")
        if shots:
            for name in (f"{which}-pictures.bmp", f"{which}-cost.bmp"):
                shutil.copy(tmp_path / name, shots)
        user32.PostMessageW(popup, 0x0111, 4902, 0)   # Cancel: nothing sent
        time.sleep(0.5)
        assert not [p for p in fake_ai.posts() if p[1] == "/v1/chat/completions"]
    finally:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(aware))
        for hwnd, _ in _windows_of(studio_run.pid):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE
        try:
            studio_run.wait(timeout=20)
        except subprocess.TimeoutExpired:
            studio_run.kill()


# ---- the AI's changes are shown before they go in (review.c) -------------------------------------------------------

BEFORE_REVIEW = 'note: a greeting\nname is "Ada"\nshwo "Hello"\nshow name\ncount is 1\nshow count\nshow "Bye"\n'
# (the AI fixes line 3, as asked, and changes line 7 too, which nobody asked for)
AI_REVIEWED = 'note: a greeting\nname is "Ada"\nshow "Hello"\nshow name\ncount is 1\nshow count\nshow "Goodbye"\n'
MINUS = "-"   # (a plain one: Consolas has no minus sign of its own)


def _fix_reviewed(built, tmp_path, review, env_more=None):
    path, said, out = tmp_path / "greeting.alk", tmp_path / "expected.txt", tmp_path / "studio.out"
    path.write_text(BEFORE_REVIEW, encoding="utf-8")
    said.write_text("It should say hello.", encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable, "ALANKAR_STUDIO_TEST_REVIEW": review,
           **(env_more or {})}
    return path, out, subprocess.Popen([str(built), "--test-no-run", "--test-fix", str(path), str(said), str(out)],
                                       env=env, stdin=subprocess.DEVNULL)


def _reviewed(out):
    seen = out.read_text(encoding="utf-8")
    report = dict(line.split("=", 1) for line in seen.split("\n--- review")[0].splitlines() if "=" in line)
    review, rest = seen.split("\n--- review\n")[1].split("\n--- output\n")
    output, editor = rest.split("\n--- editor\n")
    return report, review, output, editor


@windows_only
@pytest.mark.parametrize("choice, applied, ticks, said, result", [
    ("all", 2, ("[x]", "[x]"), "The fixed program is in the editor, not saved yet", AI_REVIEWED),
    ("some:1", 1, ("[x]", "[ ]"), "Applied 1 of 2 changes; the others were left as they were.",
     BEFORE_REVIEW.replace('shwo "Hello"', 'show "Hello"')),
    ("reject", 0, ("[x]", "[x]"), "You rejected the AI's changes: the program is as it was.", BEFORE_REVIEW),
])
def test_fix_with_ai_shows_its_changes_first_and_only_those_applied_go_in(built, tmp_path, fake_ai, settings, choice,
                                                                           applied, ticks, said, result):
    fake_ai.answer = f"```alankar\n{AI_REVIEWED}```"
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    path, out, studio_run = _fix_reviewed(built, tmp_path, choice)
    studio_run.wait(timeout=300)
    report, review, output, editor = _reviewed(out)
    assert report["exit"] == "0", output
    assert report["review_changes"] == "2" and report["review_applied"] == str(applied)
    assert report["review"] == {"all": "all", "some:1": "some", "reject": "none"}[choice]
    # (each change a row, ticked or not as the person left it, then the lines: red out, green in, two around each)
    assert review.splitlines()[:2] == [f"{ticks[0]} Change 1. Line 3: changed", f"{ticks[1]} Change 2. Line 7: changed"]
    diff = review.splitlines()[2:]
    assert diff[:6] == ["Change 1 of 2. Line 3: changed", '      1   note: a greeting', '      2   name is "Ada"',
                        f'{MINUS}     3   shwo "Hello"', '+     3   show "Hello"', '      4   show name']
    assert f'{MINUS}     7   show "Bye"' in diff and '+     7   show "Goodbye"' in diff
    assert said in output
    assert editor.strip() == result.strip()
    assert path.read_text(encoding="utf-8") == BEFORE_REVIEW   # (nothing saved: Run saves it)


@windows_only
def test_ask_ai_into_an_empty_editor_shows_every_line_as_put_in(built, tmp_path, fake_ai, settings):
    written = 'total is 0\nfor each n from 1 to 10:\n    add n to total\nshow total\n'
    fake_ai.answer = f"```alankar\n{written}```"
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    path, ask, out = tmp_path / "new.alk", tmp_path / "request.txt", tmp_path / "studio.out"
    path.write_text("", encoding="utf-8")
    ask.write_text("Add up the numbers from 1 to 10 and show the total.", encoding="utf-8")
    env = {**os.environ, "ALANKAR_STUDIO_PYTHON": sys.executable}
    subprocess.run([str(built), "--test-ask", str(path), str(ask), str(out)], env=env, timeout=300,
                   stdin=subprocess.DEVNULL)
    report, review, output, editor = _reviewed(out)
    lines = written.strip().splitlines()
    assert report["review"] == "all" and report["review_changes"] == "1"
    assert review.splitlines()[0] == "[x] Change 1. At the start: 4 lines put in"
    shown = [line for line in review.splitlines()[2:] if line]
    assert [line[:2] for line in shown] == ["+ "] * 4   # (every line green, put in, with its number)
    assert [line[10:] for line in shown] == lines
    assert editor.strip() == written.strip() and "The program is in the editor. Nothing has run" in output


@windows_only
@pytest.mark.parametrize("dpi", [96, 144, 288])
def test_the_review_window_shows_the_changes_and_fits_the_screen(built, tmp_path, fake_ai, settings, dpi):
    import shutil
    import time
    from ctypes import wintypes
    ctypes, _, user32, _ = _ui()
    fake_ai.answer = f"```alankar\n{AI_REVIEWED}```"
    settings(True, "lmstudio", "deepseek-r1-0528-qwen3-8b")
    aware = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    path, out, studio_run = _fix_reviewed(built, tmp_path, "hold:some:1", {"ALANKAR_STUDIO_TEST_DPI": str(dpi)})
    try:
        popup = _wait_for_window(studio_run.pid, "Review the AI's changes", seconds=240)
        time.sleep(1)
        diff = _text_of(user32.GetDlgItem(popup, 4202))
        assert f'{MINUS}     7   show "Bye"' in diff and '+     7   show "Goodbye"' in diff
        assert _text_of(user32.GetDlgItem(popup, 4204)) == "Apply selected (1 of 2)"
        _skip_if_the_screen_can_t_hold(popup, dpi)
        # (all of it on the screen, and every button inside the window)
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]

        class Monitor(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT),
                        ("flags", wintypes.DWORD)]
        screen = Monitor(ctypes.sizeof(Monitor))
        user32.GetMonitorInfoW(user32.MonitorFromWindow(popup, 2), ctypes.byref(screen))
        window, inside = wintypes.RECT(), wintypes.RECT()
        user32.GetWindowRect(popup, ctypes.byref(window))
        assert screen.work.left <= window.left and window.right <= screen.work.right
        assert screen.work.top <= window.top and window.bottom <= screen.work.bottom
        for button in (4203, 4204, 4205):
            user32.GetWindowRect(user32.GetDlgItem(popup, button), ctypes.byref(inside))
            assert window.left <= inside.left and inside.right <= window.right and inside.bottom <= window.bottom
        _capture(popup, tmp_path / f"review-{dpi}.bmp")
        if os.environ.get("ALANKAR_TEST_SHOTS"):
            shutil.copy(tmp_path / f"review-{dpi}.bmp", os.environ["ALANKAR_TEST_SHOTS"])
        user32.PostMessageW(popup, 0x0111, 4204, 0)   # Apply selected: the first change only
        studio_run.wait(timeout=60)
    finally:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(aware))
        if studio_run.poll() is None:
            studio_run.kill()
            studio_run.wait(timeout=20)
    report, _, output, editor = _reviewed(out)
    assert report["review"] == "some" and report["review_applied"] == "1"
    assert editor.strip() == BEFORE_REVIEW.replace('shwo "Hello"', 'show "Hello"').strip()


def test_the_ai_is_told_to_change_only_what_is_asked():
    from alankar.ai import fixer
    asked = fixer.fix_request('shwo "Hi"\n', "hi.alk", "", ["Line 1: ..."], "", [])
    assert fixer.ONLY_WHAT_IS_ASKED in asked
    assert "Leave every other line exactly as it is" in fixer.ONLY_WHAT_IS_ASKED

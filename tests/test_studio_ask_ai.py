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
                else:
                    self._reply(200, {"data": [{"id": "deepseek-r1-0528-qwen3-8b"},
                                               {"id": "text-embedding-nomic-embed-text-v1.5"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                # (header names in lower case: HTTP doesn't mind their case, and urllib capitalises them)
                fake.seen.append(("POST", self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                if fake.status != 200:
                    return self._reply(fake.status, {"error": {"message": fake.error}})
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
            user32.SendMessageW(user32.GetDlgItem(popup, 4101), 0x000C, 0, ctypes.addressof(
                ctypes.create_unicode_buffer("A game where a frog jumps over logs on a river.")))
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

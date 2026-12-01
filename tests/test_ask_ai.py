"""'ask the AI "..."' inside programs. A small server on this computer stands in for OpenRouter, so the tests
need no internet and no key."""

import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from alankar.compiler import analyse, build


def _pretend_openrouter():
    """Answers like OpenRouter: a question with 'refuse' in it gets a 429, anything else an answer."""
    seen = []

    class Answer(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers["Authorization"], body))
            question = body["messages"][0]["content"]
            if "refuse" in question:
                reply, code = {"error": {"message": "Rate limit exceeded", "code": 429}}, 429
            else:
                reply, code = {"choices": [{"message": {"role": "assistant", "content":
                               "<think>let me see</think>\n Paris, été \"quoted\"\nline 2 \U0001F600"}}]}, 200
            data = json.dumps(reply).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


def _run(source, tmp_path, server, key="sk-test"):
    exe = build(source, tmp_path / "program.exe").exe
    env = dict(os.environ, ALANKAR_AI_MODEL="test/model",
               ALANKAR_AI_ADDRESS=f"http://127.0.0.1:{server.server_address[1]}/api/v1/chat/completions")
    env.pop("OPENROUTER_API_KEY", None)
    if key:
        env["OPENROUTER_API_KEY"] = key
    return subprocess.run([str(exe)], capture_output=True, env=env, timeout=30, cwd=tmp_path)


def test_the_answer_is_text_with_the_thinking_left_out(tmp_path):
    server, seen = _pretend_openrouter()
    try:
        result = _run('ask the AI "What is the capital of France?" and call it capital\nshow capital\n'
                      'question is "Say hi"\nask the AI question\nshow the length of answer is more than 0\n',
                      tmp_path, server)
    finally:
        server.shutdown()
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode("utf-8").replace("\r\n", "\n") == (
        'Paris, été "quoted"\nline 2 \U0001F600\nyes\n')
    path, authorization, body = seen[0]
    assert path == "/api/v1/chat/completions" and authorization == "Bearer sk-test"
    assert body == {"model": "test/model", "messages": [{"role": "user", "content": "What is the capital of France?"}]}


def test_a_refusal_is_a_failure_with_the_reason(tmp_path):
    server, _ = _pretend_openrouter()
    try:
        result = _run('try to ask the AI "please refuse"; if that fails:\n    show "refused"\n'
                      'ask the AI "refuse again"\n', tmp_path, server)
    finally:
        server.shutdown()
    assert result.stdout.decode().strip() == "refused"
    assert result.returncode == 1
    assert result.stderr.decode().strip() == (
        "Line 3: 'ask the AI \"refuse again\"'. The AI couldn't answer (code 429): Rate limit exceeded")


def test_no_key_says_where_to_put_it(tmp_path):
    server, seen = _pretend_openrouter()
    try:
        result = _run('ask the AI "hi"\n', tmp_path, server, key=None)
    finally:
        server.shutdown()
    assert not seen  # nothing was sent
    assert "Put it in the OPENROUTER_API_KEY setting" in result.stderr.decode()


def test_the_question_must_be_text():
    [problem] = analyse("ask the AI 5\n").problems
    assert "ask the AI" in str(problem)

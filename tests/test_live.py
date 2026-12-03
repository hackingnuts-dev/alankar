"""Live connections (WebSocket): a website answering them ('when a message arrives at /chat:'), a program opening
one ('open a live connection to ... and call it chat', 'when a message arrives from chat:'), and a page doing the
same in a browser. Everything here talks over real connections: to the website from a small WebSocket client
written here, from an Alankar program, and from a built page run in Node (with Node's own WebSocket)."""

import base64
import contextlib
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import time
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def running(source: str, tmp_path: Path, name="site"):
    """Build a program (its port written as PORT) and run it; gives (port, process)."""
    port = free_port()
    program = tmp_path / f"{name}.alk"
    program.write_text(source.replace("PORT", str(port)), encoding="utf-8")
    exe = build(program.read_text(encoding="utf-8"), tmp_path / f"{name}.exe", path=program).exe
    process = subprocess.Popen([str(exe)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp_path,
                               env={**os.environ, "ALANKAR_WEB_QUIET": "1"})
    try:
        for _ in range(200):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.02)
        yield port, process
    finally:
        process.kill()
        process.said = [part.decode("utf-8").replace("\r\n", "\n") for part in process.communicate(timeout=10)]


class Client:
    """A WebSocket client, as small as can be (as a browser is, it masks what it sends)."""

    def __init__(self, port: int, path: str):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                       f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        head = b""
        while b"\r\n\r\n" not in head:
            got = self.s.recv(1)
            assert got, head
            head += got
        self.head = head.decode()
        expected = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        assert self.head.startswith("HTTP/1.1 101"), self.head
        assert f"Sec-WebSocket-Accept: {expected}" in self.head

    def send(self, text: str | bytes, opcode=1, last=True):
        data = text.encode() if isinstance(text, str) else text
        mask = os.urandom(4)
        head = bytes([(0x80 if last else 0) | opcode])
        if len(data) < 126:
            head += bytes([0x80 | len(data)])
        elif len(data) < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", len(data))
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", len(data))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _exactly(self, n: int) -> bytes:
        got = b""
        while len(got) < n:
            more = self.s.recv(n - len(got))
            assert more, "the connection closed"
            got += more
        return got

    def frame(self) -> tuple[int, bytes]:
        a, b = self._exactly(2)
        length = b & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._exactly(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._exactly(8))[0]
        assert not b & 0x80  # (a website's frames aren't masked)
        return a & 0x0F, self._exactly(length)

    def receive(self) -> str:
        opcode, data = self.frame()
        assert opcode == 1, (opcode, data)
        return data.decode()


CHAT = """count is 0
said is an empty list
serve a website on port PORT
when a message arrives at /chat:
    change count to count plus 1
    add message to the end of said
    if message is "divide":
        show 10 divided by (count minus count)
    send "you said: " joined with message to connection
    send message to everyone at /chat
    if message is "count":
        send "messages: " joined with count to connection
    if message is "bye":
        close connection
when someone asks for /said:
    reply with said
"""


def said_so_far(port: int) -> list:
    """The messages the chat website has handled so far, from its /said page."""
    said = socket.create_connection(("127.0.0.1", port), timeout=10)
    said.sendall(b"GET /said HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
    answer = b""
    while chunk := said.recv(65536):
        answer += chunk
    said.close()
    return json.loads(answer.split(b"\r\n\r\n", 1)[1])


def test_a_website_answers_live_connections(tmp_path):
    with running(CHAT, tmp_path) as (port, process):
        asha, ravi = Client(port, "/chat"), Client(port, "/chat")
        asha.send("hello")
        assert asha.receive() == "you said: hello"
        assert asha.receive() == "hello" and ravi.receive() == "hello"  # (to everyone at /chat)
        ravi.send("héllo " * 20000)  # (a long one, in UTF-8)
        assert ravi.receive() == "you said: " + "héllo " * 20000
        assert asha.receive() == "héllo " * 20000 and ravi.receive() == "héllo " * 20000
        ravi.send("di", last=False)  # (in pieces)
        ravi.send("vide", opcode=0)  # (its steps stop at the mistake, before sending anything; the website goes on)
        # (each connection's messages are handled as they come, so nothing says ravi's was handled before asha's
        # next one: wait until the website has it, as /said shows, so the count below is the same every time)
        deadline = time.monotonic() + 10
        while "divide" not in said_so_far(port):
            assert time.monotonic() < deadline, "the website never handled 'divide'"
            time.sleep(0.01)
        asha.send("ping me", opcode=9)
        assert asha.frame() == (10, b"ping me")
        asha.send("count")
        assert [asha.receive() for _ in range(3)] == ["you said: count", "count", "messages: 4"]
        assert ravi.receive() == "count"
        asha.send("bye")
        assert asha.receive() == "you said: bye"
        assert asha.receive() == "bye" and ravi.receive() == "bye"
        assert asha.frame() == (8, b"\x03\xe8")  # (closed by the website: 1000, done)
        ravi.send(b"\x03\xe8", opcode=8)
        assert ravi.frame()[0] == 8
        plain = socket.create_connection(("127.0.0.1", port), timeout=10)
        plain.sendall(b"GET /chat HTTP/1.1\r\nHost: x\r\n\r\n")
        assert plain.recv(100).startswith(b"HTTP/1.1 426")
        kept = said_so_far(port)
        assert kept[0] == "hello" and kept[2:] == ["divide", "count", "bye"]  # (kept after the message's steps)
    assert "While handling a message at /chat: Line 8:" in process.said[1]
    assert "I can't divide by zero" in process.said[1]


def test_a_program_opens_a_live_connection(tmp_path):
    client = """try to open a live connection to "ws://127.0.0.1:PORT/nowhere" and call it lost; if that fails:
    show "no connection at /nowhere"
open a live connection to "ws://127.0.0.1:PORT/chat" and call it chat
got is 0
send "hello" to chat
when a message arrives from chat:
    show "got: " joined with message
    change got to got plus 1
    if got is 2:
        send "count" to chat
    if got is 5:
        close chat
show "connected"
"""
    with running(CHAT, tmp_path) as (port, _):
        program = tmp_path / "client.alk"
        program.write_text(client.replace("PORT", str(port)), encoding="utf-8")
        exe = build(program.read_text(encoding="utf-8"), tmp_path / "client.exe", path=program).exe
        done = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert done.returncode == 0, done.stderr
    assert done.stdout.replace("\r\n", "\n") == ("no connection at /nowhere\nconnected\ngot: you said: hello\n"
                                                 "got: hello\ngot: you said: count\ngot: count\ngot: messages: 2\n")


def test_opening_a_connection_that_isnt_there_is_a_failure(tmp_path):
    port = free_port()
    program = tmp_path / "client.alk"
    program.write_text(f'open a live connection to "ws://127.0.0.1:{port}/chat" and call it chat\n'
                       'when a message arrives from chat:\n    show message\n', encoding="utf-8")
    exe = build(program.read_text(encoding="utf-8"), tmp_path / "client.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 1
    assert f"I couldn't open a live connection to 'ws://127.0.0.1:{port}/chat': there was no answer." in done.stderr
    program.write_text('open a live connection to "127.0.0.1/chat" and call it chat\n', encoding="utf-8")
    exe = build(program.read_text(encoding="utf-8"), tmp_path / "client.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    assert "isn't the address of a live connection: it starts with ws://" in done.stderr


PAGE_RUNNER = r"""
const fs = require('fs');
const [, , shimFile, pageFile, wasmFile, base] = process.argv;
const Alankar = require(shimFile), AlankarPage = require(pageFile);
class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.style = {}; this.own = '';
    this.listeners = {}; this.value = ''; this.classList = { add() {} }; }
  appendChild(c) { this.children.push(c); c.parentNode = this; return c; }
  setAttribute() {} addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  remove() {} get textContent() { return this.own; } set textContent(v) { this.own = String(v); }
}
const document = { body: new Element('body'), title: '', createElement: (tag) => new Element(tag) };
const io = { write: (text, problem) => process.stdout.write((problem ? 'PROBLEM: ' : '') + text), ask: () => null,
  page: { bridge: AlankarPage, document, window: null, files: {}, fetch, base, WebSocket } };
Alankar.run(fs.readFileSync(wasmFile), io).then((code) => { console.log('ENDED ' + code); process.exit(0); },
                                                (e) => { console.log('ERROR ' + e.message); process.exit(0); });
setTimeout(() => { console.log('TIMED OUT'); process.exit(0); }, 20000);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node runs the page")
def test_a_page_opens_a_live_connection_to_its_website(tmp_path):
    from alankar.backend.web import build_for_web
    page = """open a live connection to "/chat" and call it chat
got is 0
send "from the page" to chat
when a message arrives from chat:
    change got to got plus 1
    show got joined with ": " joined with message
    if got is 2:
        close chat
"""
    program = tmp_path / "page.alk"
    program.write_text(page, encoding="utf-8")
    made = build_for_web(page, program, tmp_path / "page_web")
    runner = tmp_path / "run.js"
    runner.write_text(PAGE_RUNNER, encoding="utf-8")
    with running(CHAT, tmp_path) as (port, _):
        done = subprocess.run(["node", "--no-warnings", str(runner), str(made.folder / "alankar.js"),
                               str(made.folder / "alankar_page.js"), str(made.wasm), f"http://127.0.0.1:{port}/"],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.stdout.replace("\r\n", "\n") == "1: you said: from the page\n2: from the page\nENDED 0\n", \
        done.stdout + done.stderr


def problem(source: str) -> str:
    found = analyse(source).problems
    assert found, "expected a mistake"
    return str(found[0])


def test_mistakes_with_live_connections_are_explained():
    assert "There is no live connection called 'chat'" in problem("when a message arrives from chat:\n    show 1\n")
    assert "The website has no live connections at /room" in problem(
        "serve a website on port 8000\nwhen a message arrives at /chat:\n    send message to everyone at /room\n")
    assert "A message on a live connection isn't answered with 'reply'" in problem(
        'serve a website on port 8000\nwhen a message arrives at /chat:\n    reply with "hi"\n')
    assert "A message is text, but 'a list of 1, 2' is a list" in problem(
        'open a live connection to "ws://x/chat" and call it chat\nsend a list of 1, 2 to chat\n')
    assert "is written at the left edge" in problem(
        'open a live connection to "ws://x/chat" and call it chat\nif yes:\n'
        '    when a message arrives from chat:\n        show message\n')
    assert "can't open live connections of its own yet" in problem(
        'serve a website on port 8000\nopen a live connection to "ws://x/chat" and call it chat\n'
        'when a message arrives from chat:\n    show message\n')
    assert "is a whole number" in problem('open a live connection to 5 and call it chat\n') or \
        "open a live connection to" in problem('open a live connection to 5 and call it chat\n')


def test_a_window_program_with_a_live_connection_builds(tmp_path):
    source = """create a window called Talk
add a text box called typed
add a button called go showing "Send"
add a list called heard
open a live connection to "ws://127.0.0.1:8000/chat" and call it chat
when go is clicked:
    send typed's text to chat
when a message arrives from chat:
    add message to heard
"""
    assert build(source, tmp_path / "chat.exe", path=tmp_path / "chat.alk").exe.exists()

"""The debugger: 'pause here', 'show me the value of', 'alankar debug' in a terminal, and the debug adapter
VS Code uses (spoken to here exactly as VS Code speaks to it)."""

import json
import os
import queue
import subprocess
import sys
import threading

from alankar.compiler import build

PROGRAM = """to double a number:
    answer is number times 2
    pause here
    give back answer

total is 5
names is a list of "Asha", "Ravi"
pause here
show me the value of total
show double total
total is 7
show "end"
"""


def test_pause_here_does_nothing_and_show_me_shows_the_name_when_simply_run(tmp_path):
    exe = build(PROGRAM, tmp_path / "program.exe").exe
    result = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert result.stdout.decode().splitlines() == ["total is 5", "10", "end"]


def test_a_debug_build_runs_like_any_other_without_a_debugger(tmp_path):
    exe = build(PROGRAM, tmp_path / "program.exe", debugging=True).exe
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALANKAR_DEBUG")}
    result = subprocess.run([str(exe)], capture_output=True, timeout=30, env=env)
    assert result.stdout.decode().splitlines() == ["total is 5", "10", "end"]


def test_alankar_debug_in_a_terminal(tmp_path):
    program = tmp_path / "program.alk"
    program.write_text(PROGRAM, encoding="utf-8")
    typed = ("show me the value of total\nshow me everything\nshow me the value of nope\nnext\nnext\ngo on\n"
             "show me everything\ngo on\n")
    result = subprocess.run([sys.executable, "-m", "alankar", "debug", str(program)], input=typed.encode(),
                            capture_output=True, timeout=120)
    said = result.stdout.decode().replace("\r\n", "\n")
    assert result.returncode == 0, result.stderr.decode()
    assert "Paused at line 8: pause here\n(debug) total is 5\n" in said
    assert "(debug) total is 5\nnames is Asha, Ravi\n" in said
    assert "There is no name 'nope' here yet." in said
    assert "Paused at line 9: show me the value of total" in said and "Paused at line 10: show double total" in said
    assert "Paused at line 3: pause here\n(debug) number is 5\nanswer is 10\n" in said
    assert said.endswith("10\nend\n")


def test_breakpoints_from_the_command_line(tmp_path):
    program = tmp_path / "program.alk"
    program.write_text('total is 1\ntotal is 2\nshow total\n', encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "alankar", "debug", str(program), "--stop-at", "2"],
                            input=b"show me the value of total\nnext\nshow me the value of total\ngo on\n",
                            capture_output=True, timeout=120)
    said = result.stdout.decode().replace("\r\n", "\n")
    assert "Paused at line 2: total is 2\n(debug) total is 1\n" in said
    assert "Paused at line 3: show total\n(debug) total is 2\n" in said


class _Editor:
    """Speaks the Debug Adapter Protocol to 'python -m alankar.debugger', the way VS Code does."""

    def __init__(self):
        self.process = subprocess.Popen([sys.executable, "-m", "alankar.debugger"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE)
        self.seq = 0
        self.messages: queue.Queue = queue.Queue()
        self.events: list[dict] = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        stream = self.process.stdout
        while True:
            header = stream.readline()
            if not header:
                return
            length = int(header.decode().split(":")[1])
            stream.readline()
            self.messages.put(json.loads(stream.read(length)))

    def request(self, command, **arguments):
        self.seq += 1
        body = json.dumps({"seq": self.seq, "type": "request", "command": command, "arguments": arguments}).encode()
        self.process.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        self.process.stdin.flush()
        while True:
            message = self.messages.get(timeout=120)
            if message["type"] == "response" and message["request_seq"] == self.seq:
                return message
            self.events.append(message)

    def wait_for(self, event):
        for message in self.events:
            if message.get("event") == event:
                self.events.remove(message)
                return message
        while True:
            message = self.messages.get(timeout=120)
            if message.get("event") == event:
                return message
            self.events.append(message)

    def output(self):
        return "".join(m["body"]["output"] for m in self.events
                       if m.get("event") == "output" and m["body"]["category"] == "stdout")


def test_vs_code_debugging_with_breakpoints_stepping_and_values(tmp_path):
    program = tmp_path / "program.alk"
    program.write_text(PROGRAM, encoding="utf-8")
    editor = _Editor()
    try:
        assert editor.request("initialize", adapterID="alankar")["body"]["supportsConfigurationDoneRequest"]
        editor.wait_for("initialized")
        assert editor.request("launch", program=str(program))["success"]
        reply = editor.request("setBreakpoints", source={"path": str(program)}, breakpoints=[{"line": 10}])
        assert reply["body"]["breakpoints"] == [{"verified": True, "line": 10}]
        editor.request("configurationDone")

        assert editor.wait_for("stopped")["body"]["reason"] == "pause"  # the 'pause here' on line 8
        [frame] = editor.request("stackTrace", threadId=1)["body"]["stackFrames"]
        assert frame["line"] == 8 and frame["name"] == "pause here"
        scope = editor.request("scopes", frameId=1)["body"]["scopes"][0]
        names = editor.request("variables", variablesReference=scope["variablesReference"])["body"]["variables"]
        assert [(v["name"], v["type"], v["value"]) for v in names] == [
            ("total", "whole number", "5"), ("names", "list of text", "Asha, Ravi")]
        assert editor.request("evaluate", expression="total", context="hover")["body"]["result"] == "5"
        assert not editor.request("evaluate", expression="nope", context="hover")["success"]

        editor.request("next", threadId=1)
        assert editor.wait_for("stopped")["body"]["reason"] == "step"
        assert editor.request("stackTrace", threadId=1)["body"]["stackFrames"][0]["line"] == 9

        editor.request("continue", threadId=1)
        assert editor.wait_for("stopped")["body"]["reason"] == "breakpoint"
        assert editor.request("stackTrace", threadId=1)["body"]["stackFrames"][0]["line"] == 10
        editor.request("setBreakpoints", source={"path": str(program)}, breakpoints=[])

        editor.request("continue", threadId=1)
        assert editor.wait_for("stopped")["body"]["reason"] == "pause"  # inside 'double'
        names = editor.request("variables", variablesReference=1)["body"]["variables"]
        assert [(v["name"], v["value"]) for v in names] == [("number", "5"), ("answer", "10")]

        editor.request("continue", threadId=1)
        assert editor.wait_for("exited")["body"]["exitCode"] == 0
        editor.wait_for("terminated")
        assert editor.output() == "total is 5\n10\nend\n"
        editor.request("disconnect")
    finally:
        editor.process.kill()


def test_vs_code_is_told_about_mistakes_instead_of_debugging(tmp_path):
    program = tmp_path / "broken.alk"
    program.write_text("show totl\n", encoding="utf-8")
    editor = _Editor()
    try:
        editor.request("initialize", adapterID="alankar")
        reply = editor.request("launch", program=str(program))
        assert not reply["success"] and "has mistakes" in reply["message"]
        editor.wait_for("terminated")
        assert any("I don't know the name 'totl'" in m["body"]["output"] for m in editor.events
                   if m.get("event") == "output")
    finally:
        editor.process.kill()

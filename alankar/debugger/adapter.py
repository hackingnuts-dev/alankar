"""A debug adapter for Alankar: lets VS Code (or any editor that speaks the Debug Adapter Protocol) debug
programs, with breakpoints, stepping line by line, the value of every name, and hovering over a name.

    python -m alankar.debugger

It talks DAP with the editor over standard input and output. To debug a program it builds it for debugging
(each line may pause: see alankar/runtime/debug.py) and runs it with ALANKAR_DEBUG=protocol, so that while
the program is paused it reads short commands on its standard input and answers with lines starting with
the byte 01. Everything else the program shows goes to the Debug Console. When the program asks a question
('ask for age'), type the answer in the Debug Console.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

MARK = "\x01"
THREAD = 1


class Adapter:
    def __init__(self, incoming, outgoing):
        self.incoming, self.outgoing = incoming, outgoing
        self.seq = 0
        self.writing = threading.Lock()
        self.program: Path | None = None
        self.exe: Path | None = None
        import shutil
        import weakref
        from ..workfolders import new_work_folder
        self.work = new_work_folder("alankar-debug-")
        weakref.finalize(self, shutil.rmtree, self.work, True)  # (removed with the adapter)
        self.breakpoints: dict[str, list[int]] = {}  # file (lower case) -> lines
        self.sent_breakpoints: list[int] | None = None
        self.process: subprocess.Popen | None = None
        self.paused_at: int | None = None
        self.stepping = False
        self.stop_on_entry = False
        self.answers: queue.Queue = queue.Queue()
        self.finished = threading.Event()

    # --- the wire ---------------------------------------------------------------------------
    def read_message(self) -> dict | None:
        length = None
        while True:
            header = self.incoming.readline()
            if not header:
                return None
            header = header.decode("ascii").strip()
            if not header:
                break
            name, _, value = header.partition(":")
            if name.lower() == "content-length":
                length = int(value)
        return json.loads(self.incoming.read(length).decode("utf-8")) if length else None

    def send(self, message: dict) -> None:
        with self.writing:
            self.seq += 1
            message["seq"] = self.seq
            body = json.dumps(message).encode("utf-8")
            self.outgoing.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
            self.outgoing.flush()

    def event(self, name: str, body: dict | None = None) -> None:
        self.send({"type": "event", "event": name, "body": body or {}})

    def respond(self, request: dict, body: dict | None = None, error: str | None = None) -> None:
        reply = {"type": "response", "request_seq": request["seq"], "command": request["command"],
                 "success": error is None, "body": body or {}}
        if error:
            reply["message"] = error
            reply["body"] = {"error": {"id": 1, "format": error, "showUser": True}}
        self.send(reply)

    def output(self, text: str, category: str = "stdout") -> None:
        if text:
            self.event("output", {"category": category, "output": text})

    # --- the program --------------------------------------------------------------------------
    def command(self, text: str) -> list[str]:
        """Send a command to the paused program; the lines of its answer (up to its 'end')."""
        self.process.stdin.write((text + "\n").encode("utf-8"))
        self.process.stdin.flush()
        lines = []
        while True:
            line = self.answers.get(timeout=30)
            if line is None or line == "end":
                return lines
            lines.append(line)

    def go(self, text: str) -> None:
        """Let the paused program carry on ('continue', or 'step' to the next line)."""
        self._send_breakpoints()
        self.paused_at = None
        self.stepping = text == "step"
        self.process.stdin.write((text + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def _lines(self) -> list[int]:
        return self.breakpoints.get(str(self.program).lower(), []) if self.program else []

    def _send_breakpoints(self) -> None:
        if self.paused_at is not None and self.sent_breakpoints != self._lines():
            self.command("breakpoints " + ",".join(map(str, self._lines())))
            self.sent_breakpoints = self._lines()

    def _read_output(self) -> None:
        """What the program shows: protocol lines (paused, values) and everything else, for the Debug Console."""
        waiting = b""
        stream = self.process.stdout
        while True:
            chunk = stream.read1(65536) if hasattr(stream, "read1") else stream.read(1)
            if not chunk:
                break
            waiting += chunk
            *lines, waiting = waiting.split(b"\n")
            for raw in lines:
                line = raw.decode("utf-8", "replace").rstrip("\r")
                if line.startswith(MARK):
                    self._protocol(line[1:])
                else:
                    self.output(line + "\n")
            if waiting and not waiting.startswith(MARK.encode()):  # a question waiting for an answer
                self.output(waiting.decode("utf-8", "replace"))
                waiting = b""
        code = self.process.wait()
        self.answers.put(None)
        self.event("exited", {"exitCode": code})
        self.event("terminated")
        self.finished.set()

    def _read_errors(self) -> None:
        for raw in iter(self.process.stderr.readline, b""):
            self.output(raw.decode("utf-8", "replace").replace("\r\n", "\n"), "stderr")

    def _protocol(self, line: str) -> None:
        if line.startswith("paused "):
            self.paused_at = int(line.split()[1])
            reason = ("breakpoint" if self.paused_at in self._lines() and not self.stepping
                      else "step" if self.stepping else "pause")
            text = {"pause": "Paused at 'pause here'", "step": "Paused on the next line",
                    "breakpoint": "Paused at a breakpoint"}[reason]
            self.event("stopped", {"reason": "entry" if self.stop_on_entry and reason == "step" else reason,
                                   "description": text, "threadId": THREAD, "allThreadsStopped": True})
            self.stop_on_entry = False
        elif line.startswith("name\t"):
            self.answers.put(line)
        elif line == "end":
            self.answers.put("end")

    def _values(self, asked: str) -> list[dict]:
        found = []
        for line in self.command(asked):
            _, name, kind, value = line.split("\t", 3)
            found.append({"name": name, "type": kind, "value": value.replace("\\n", "\n").replace("\\t", "\t"),
                          "variablesReference": 0})
        return found

    def start(self) -> None:
        env = dict(os.environ, ALANKAR_DEBUG="protocol", ALANKAR_BREAKPOINTS=",".join(map(str, self._lines())))
        if self.stop_on_entry:
            env["ALANKAR_DEBUG_STEP"] = "1"
            self.stepping = True
        self.sent_breakpoints = self._lines()
        self.process = subprocess.Popen([str(self.exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, cwd=self.program.parent, env=env)
        threading.Thread(target=self._read_output, daemon=True).start()
        threading.Thread(target=self._read_errors, daemon=True).start()

    # --- requests -----------------------------------------------------------------------------
    def handle(self, request: dict) -> bool:
        """Answer one request; False when the session is over."""
        command, args = request["command"], request.get("arguments") or {}
        handler = getattr(self, "on_" + command, None)
        if handler is None:
            self.respond(request, error=f"Alankar's debugger can't do '{command}'.")
            return True
        return handler(request, args) is not False

    def on_initialize(self, request, args):
        self.respond(request, {"supportsConfigurationDoneRequest": True, "supportsEvaluateForHovers": True,
                               "supportsTerminateRequest": True})
        self.event("initialized")

    def on_launch(self, request, args):
        from ..compiler import analyse, build, read_source
        from ..errors import AlankarError, BuildError
        program = Path(args.get("program", "")).resolve()
        if not program.exists():
            self.respond(request, error=f"I can't find the program '{program}'.")
            return
        self.program = program
        self.stop_on_entry = bool(args.get("stopOnEntry"))
        source = read_source(program)
        problems = analyse(source, program).problems
        if problems:
            self.output("".join(f"{p}\n" for p in problems), "stderr")
            self.respond(request, error=f"{program.name} has mistakes, so it can't be debugged yet. "
                                        f"They are underlined, and listed in the Debug Console.")
            self.event("terminated")
            return
        try:
            self.exe = build(source, self.work / (program.stem + ".exe"), path=program,
                             debugging=True).exe
        except (AlankarError, BuildError) as problem:
            self.respond(request, error=f"Build problem: {problem}")
            self.event("terminated")
            return
        self.output(f"Debugging {program.name}. It pauses at breakpoints and 'pause here' lines. While it runs, "
                    f"type answers to its questions here.\n", "console")
        self.respond(request)

    def on_setBreakpoints(self, request, args):
        path = str(Path(args.get("source", {}).get("path", "")).resolve()).lower()
        lines = sorted({b["line"] for b in args.get("breakpoints", [])})
        self.breakpoints[path] = lines
        if self.paused_at is not None:
            self._send_breakpoints()
        self.respond(request, {"breakpoints": [{"verified": True, "line": line} for line in lines]})

    def on_setExceptionBreakpoints(self, request, args):
        self.respond(request, {"breakpoints": []})

    def on_configurationDone(self, request, args):
        self.respond(request)
        if self.exe is not None and self.process is None:
            self.start()

    def on_threads(self, request, args):
        self.respond(request, {"threads": [{"id": THREAD, "name": self.program.name if self.program else "program"}]})

    def on_stackTrace(self, request, args):
        frames = []
        if self.paused_at is not None:
            lines = self.program.read_text(encoding="utf-8-sig").splitlines()
            said = lines[self.paused_at - 1].strip() if self.paused_at <= len(lines) else ""
            frames.append({"id": 1, "name": said or f"line {self.paused_at}", "line": self.paused_at, "column": 1,
                           "source": {"name": self.program.name, "path": str(self.program)}})
        self.respond(request, {"stackFrames": frames, "totalFrames": len(frames)})

    def on_scopes(self, request, args):
        self.respond(request, {"scopes": [{"name": "Names", "variablesReference": 1, "expensive": False}]})

    def on_variables(self, request, args):
        found = self._values("names") if self.paused_at is not None else []
        self.respond(request, {"variables": found})

    def on_evaluate(self, request, args):
        expression = args.get("expression", "").strip()
        if self.paused_at is not None:
            asked = expression[len("show me the value of "):] if expression.startswith("show me the value of ") \
                else expression
            found = self._values(f"value {asked}")
            if found:
                self.respond(request, {"result": found[0]["value"], "type": found[0]["type"], "variablesReference": 0})
            else:
                self.respond(request, error=f"There is no name '{asked}' here yet.")
        elif self.process is not None and self.process.poll() is None and args.get("context") == "repl":
            self.process.stdin.write((expression + "\n").encode("utf-8"))  # an answer to the program's question
            self.process.stdin.flush()
            self.respond(request, {"result": "", "variablesReference": 0})
        else:
            self.respond(request, error="The program isn't paused.")

    def on_continue(self, request, args):
        if self.paused_at is not None:
            self.go("continue")
        self.respond(request, {"allThreadsContinued": True})

    def on_next(self, request, args):
        if self.paused_at is not None:
            self.go("step")
        self.respond(request)

    on_stepIn = on_next

    def on_stepOut(self, request, args):
        self.on_continue(request, args)

    def on_pause(self, request, args):
        self.respond(request, error="An Alankar program pauses at breakpoints and 'pause here' lines.")

    def on_terminate(self, request, args):
        self._end()
        self.respond(request)

    def on_disconnect(self, request, args):
        self._end()
        self.respond(request)
        return False

    def _end(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.finished.wait(5)

    def serve(self) -> None:
        while True:
            message = self.read_message()
            if message is None:
                break
            if message.get("type") == "request" and not self.handle(message):
                break
        self._end()


def main() -> int:
    Adapter(sys.stdin.buffer, sys.stdout.buffer).serve()
    return 0

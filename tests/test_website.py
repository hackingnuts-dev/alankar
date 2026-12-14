"""The web pillar's website: 'serve a website on port 8000', the steps for each address, replies (text, pages
filled in from a file, JSON, files, going elsewhere), forms, mistakes that answer one request and go on, and a
request's memory, given back after each request."""

import contextlib
import http.client
import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.reader.lexer import TokenKind, read_line


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def website(source: str, tmp_path: Path, files: dict | None = None):
    """Build the program (its port written as PORT), run it, and give a way to ask it things."""
    port = free_port()
    program = tmp_path / "site.alk"
    program.write_text(source.replace("PORT", str(port)), encoding="utf-8")
    for name, text in (files or {}).items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8", newline="\n")
    exe = build(program.read_text(encoding="utf-8"), tmp_path / "site.exe", path=program).exe
    running = subprocess.Popen([str(exe)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp_path,
                               env={**os.environ, "ALANKAR_WEB_QUIET": "1"})
    asked = Asker(port, running)
    try:
        for _ in range(200):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if running.poll() is not None:
                    break
                time.sleep(0.02)
        yield asked
    finally:
        running.kill()
        out, err = running.communicate(timeout=10)
        asked.shown = out.decode("utf-8").replace("\r\n", "\n")
        asked.said = err.decode("utf-8").replace("\r\n", "\n")


class Asker:
    def __init__(self, port: int, running):
        self.port, self.running = port, running
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.shown = self.said = ""

    def __call__(self, path: str, method: str = "GET", form: dict | None = None, body=None, headers=None):
        headers = dict(headers or {})
        if form is not None:
            body = urllib.parse.urlencode(form)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        self.connection.request(method, path, body=body, headers=headers)
        answer = self.connection.getresponse()
        answer.text = answer.read().decode("utf-8")
        return answer


def problem(source: str, folder: Path | None = None) -> str:
    path = folder / "site.alk" if folder else None
    if path:
        path.write_text(source, encoding="utf-8")
    found = analyse(source, path=path).problems
    assert found, "expected a mistake"
    return str(found[0])


# --- reading ------------------------------------------------------------------------------------------------------

def test_an_address_is_written_as_it_is_and_read_as_text():
    tokens = read_line(1, "when someone asks for /orders/list:").tokens
    assert (tokens[4].kind, tokens[4].value) == (TokenKind.TEXT, "/orders/list")
    assert [t.value for t in read_line(1, "reply by going to /").tokens][-1] == "/"
    with pytest.raises(Exception, match="Alankar writes maths in words"):
        read_line(1, "show 10 / 2")


# --- what is refused ----------------------------------------------------------------------------------------------

def test_mistakes_with_a_website_are_explained():
    assert "'reply' answers a request, and is used in the steps that answer one" in problem('reply with "hi"\n')
    assert "this program doesn't serve one" in problem('when someone asks for /:\n    reply with "hi"\n')
    assert "is written at the left edge" in problem(
        'serve a website on port 8000\nif 1 is 1:\n    when someone asks for /:\n        reply with "hi"\n')
    assert "There are already steps for /a/, on line 2" in problem(
        'serve a website on port 8000\nwhen someone asks for /a:\n    reply with "1"\n'
        'when someone asks for /a/:\n    reply with "2"\n')
    assert "The steps for /a never reply" in problem(
        'serve a website on port 8000\nwhen someone asks for /a:\n    show "hi"\n')
    assert "A website can't be on port 70000" in problem('serve a website on port 70000\n')
    assert "A website's port is a whole number" in problem('serve a website on port "8000"\n')
    assert "already serves a website" in problem('serve a website on port 8000\nserve a website on port 8001\n')
    assert "isn't an address of the website" in problem(
        'serve a website on port 8000\nwhen someone asks for orders:\n    reply with "hi"\n')
    assert "A request has no 'size'" in problem(
        "serve a website on port 8000\nwhen someone asks for /:\n    reply with request's size\n")
    assert "'stop the website' is used in the steps that answer a request" in problem('stop the website\n')


def test_a_page_file_is_checked_as_alankar_before_the_program_is_built(tmp_path):
    source = "serve a website on port 8000\nwhen someone asks for /:\n    reply with the page front.html\n"
    assert "I can't find the page \"front.html\" next to the program" in problem(source, tmp_path)
    (tmp_path / "front.html").write_text("<p>Hi</p>\n<p>{{ guest }}</p>\n", encoding="utf-8")
    said = problem(source, tmp_path)
    assert said.startswith("front.html, line 2: 'guest'. I don't know the name 'guest'")
    (tmp_path / "front.html").write_text("{{ for each x in a list of 1, 2 }}{{ x }}\n", encoding="utf-8")
    assert "has no {{ end }}" in problem(source, tmp_path)
    (tmp_path / "front.html").write_text("{{ otherwise }}\n", encoding="utf-8")
    assert "has no {{ if ... }} before it" in problem(source, tmp_path)
    (tmp_path / "front.html").write_text("{{ if 3 }}x{{ end }}\n", encoding="utf-8")
    assert "front.html, line 1" in problem(source, tmp_path)


# --- answering ----------------------------------------------------------------------------------------------------

SHOP = """orders is a list of "tea", "cake"
serve a website on port PORT
when someone asks for /:
    reply with the page front.html
when someone asks for /orders:
    reply with orders
when someone sends a form to /order:
    add the form's item to the end of orders
    reply by going to /
when someone asks for /hello:
    reply with "Hello, " joined with the form's name
when someone asks for /status:
    reply with "No such room", status 404
when someone asks for /info:
    reply with request's method joined with " " joined with request's path joined with " " joined with the form
"""

FRONT = """<!doctype html>
<style> body { margin: 0 } </style>
<h1>Orders ({{ the length of orders }})</h1>
<ul>{{ for each order in orders }}<li>{{ order }}</li>{{ end }}</ul>
{{ if the length of orders is more than 2 }}<p>Busy</p>{{ otherwise }}<p>Quiet</p>{{ end }}
"""


def test_a_website_answers_with_pages_json_forms_and_going_elsewhere(tmp_path):
    with website(SHOP, tmp_path, {"front.html": FRONT}) as ask:
        page = ask("/")
        assert page.status == 200 and page.getheader("Content-Type") == "text/html; charset=utf-8"
        assert "<style> body { margin: 0 } </style>" in page.text  # (a page's own braces are left alone)
        assert "<h1>Orders (2)</h1>\n<ul><li>tea</li><li>cake</li></ul>\n<p>Quiet</p>" in page.text
        orders = ask("/orders")
        assert orders.getheader("Content-Type") == "application/json; charset=utf-8"
        assert json.loads(orders.text) == ["tea", "cake"]
        sent = ask("/order", "POST", form={"item": "<script>x</script>"})
        assert (sent.status, sent.getheader("Location")) == (303, "/")
        sent = ask("/order", "POST", body=json.dumps({"item": "jam é"}),
                   headers={"Content-Type": "application/json"})
        assert sent.status == 303
        assert json.loads(ask("/orders").text) == ["tea", "cake", "<script>x</script>", "jam é"]
        page = ask("/")
        assert "<li>&lt;script&gt;x&lt;/script&gt;</li><li>jam é</li>" in page.text and "<p>Busy</p>" in page.text
        hello = ask("/hello?name=Asha+K")
        assert (hello.text, hello.getheader("Content-Type")) == ("Hello, Asha K", "text/plain; charset=utf-8")
        assert ask("/hello").text == "Hello, "  # (a field that wasn't sent is "")
        assert (ask("/status").status, ask("/status").text) == (404, "No such room")
        assert ask("/info?x=1&y=two").text == 'GET /info {"x": "1", "y": "two"}'
        assert ask("/nothing/here").status == 404
        wrong = ask("/orders", "POST", body="")
        assert (wrong.status, wrong.getheader("Allow")) == (405, "GET, HEAD")
        whole = ask("/orders")
        head = ask("/orders", "HEAD")
        assert head.status == 200 and head.text == ""
        assert head.getheader("Content-Length") == str(len(whole.text.encode("utf-8")))


def test_files_are_served_from_the_folder_and_never_from_outside_it(tmp_path):
    source = ('serve a website on port PORT from the folder public\nwhen someone asks for /note:\n'
              '    reply with the file note.txt\n')
    files = {"public/style.css": "p { color: red }\n", "public/index.html": "<p>Home</p>\n", "note.txt": "a note\n",
             "secret.txt": "no\n"}
    with website(source, tmp_path, files) as ask:
        css = ask("/style.css")
        assert (css.status, css.getheader("Content-Type"), css.text) == (200, "text/css; charset=utf-8",
                                                                         "p { color: red }\n")
        assert ask("/").text == "<p>Home</p>\n"
        assert ask("/note").text == "a note\n"
        for sneaky in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%5csecret.txt", "/C:/Windows/win.ini"):
            assert ask(sneaky).status == 404, sneaky


def test_a_mistake_answers_that_request_with_an_error_and_the_website_goes_on(tmp_path):
    source = """serve a website on port PORT
when someone asks for /divide:
    n is the number in the form's n
    reply with "100 divided by n is " joined with (the whole part of 100 divided by n)
when someone asks for /maybe:
    if the form's x is "yes":
        reply with "yes"
"""
    with website(source, tmp_path) as ask:
        assert ask("/divide?n=4").text == "100 divided by n is 25"
        broken = ask("/divide?n=0")
        assert broken.status == 500 and "Something went wrong" in broken.text
        assert ask("/divide?n=abc").status == 500
        assert ask("/divide?n=5").text == "100 divided by n is 20"
        assert ask("/maybe?x=yes").text == "yes"
        assert ask("/maybe?x=no").status == 500
    assert "While answering GET /divide: Line 4:" in ask.said and "I can't divide by zero" in ask.said
    assert "While answering GET /divide: Line 3: 'n is the number in the form's n'. \"abc\" isn't a number." \
        in ask.said
    assert "The steps for GET /maybe finished without a reply" in ask.said


def test_what_a_request_changes_outlives_it_and_its_own_memory_is_given_back(tmp_path):
    source = """names is an empty list
count is 0
serve a website on port PORT
when someone sends a form to /name:
    greeting is "Hello, " joined with the form's name
    add greeting to the end of names
    remember a visit with who greeting
    reply with "ok"
when someone asks for /names:
    reply with names
when someone asks for /visits:
    reply with every visit
when someone asks for /work:
    change count to count plus 1
    big is ""
    repeat 500 times:
        change big to big joined with "xxxxxxxxxxxxxxxxxxxx"
    reply with "count " joined with count joined with ", " joined with the length of big
"""
    with website(source, tmp_path) as ask:
        ask("/name", "POST", form={"name": "Asha"})
        ask("/name", "POST", form={"name": "Ravi"})
        for _ in range(300):  # (each request makes 2.5 MB of text, given back when it is answered)
            last = ask("/work")
        assert last.text == "count 300, 10000"
        assert json.loads(ask("/names").text) == ["Hello, Asha", "Hello, Ravi"]
        assert json.loads(ask("/visits").text) == [{"who": "Hello, Asha"}, {"who": "Hello, Ravi"}]
        used = _memory(ask.running.pid)
        assert used < 200e6, f"{used / 1e6:.0f} MB"  # (without its own memory, 300 requests would use 750 MB)


def _memory(pid: int) -> int:
    """The most memory the program has had: its peak commit on Windows, its peak resident size on Linux."""
    if sys.platform.startswith("linux"):
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
        raise AssertionError("no VmHWM in /proc/PID/status")
    import ctypes
    import ctypes.wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.wintypes.DWORD), ("PageFaultCount", ctypes.wintypes.DWORD),
                    *((name, ctypes.c_size_t) for name in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                        "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage",
                        "PeakPagefileUsage"))]
    handle = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x0010, False, pid)
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
    ctypes.windll.kernel32.CloseHandle(handle)
    return counters.PeakPagefileUsage


def test_show_writes_as_requests_are_answered_and_stop_the_website_ends_it(tmp_path):
    source = """serve a website on port PORT
when someone asks for /hello:
    show "asked for " joined with request's path
    reply with "hi"
when someone asks for /stop:
    reply with "bye"
    stop the website
show "the website is ready"
"""
    with website(source, tmp_path) as ask:
        assert ask("/hello").text == "hi"
        assert ask("/stop").text == "bye"
        ask.running.wait(timeout=10)
        assert ask.running.returncode == 0
    assert ask.shown == "the website is ready\nasked for /hello\n"


def test_many_connections_at_once_are_all_answered(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    source = """count is 0
serve a website on port PORT
when someone asks for /next:
    change count to count plus 1
    reply with count
"""
    with website(source, tmp_path) as ask:
        def client(_):
            connection = http.client.HTTPConnection("127.0.0.1", ask.port, timeout=20)
            got = []
            for _ in range(50):
                connection.request("GET", "/next")
                got.append(int(connection.getresponse().read()))
            return got
        with ThreadPoolExecutor(32) as pool:
            answers = [n for got in pool.map(client, range(32)) for n in got]
    assert sorted(answers) == list(range(1, 32 * 50 + 1))  # (one at a time: every number given once)


def test_a_port_another_program_holds_is_refused_saying_which_port_and_one_that_is_free(
        tmp_path, another_program_holding_a_port):
    import re
    port, pid = another_program_holding_a_port   # (a stand-in, conftest.py: started and stopped by this test)
    program = tmp_path / "site.alk"
    program.write_text(f'serve a website on port {port}\nwhen someone asks for /:\n    reply with "hi"\n',
                       encoding="utf-8")
    exe = build(program.read_text(), tmp_path / "site.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=30)
    said = done.stderr.decode()
    assert done.returncode == 1, said
    assert f"The website can't use port {port}: another program" in said
    assert "is already using it. Close that program, or choose another port: 'serve a website on port " in said
    if sys.platform == "win32":   # (Windows says which program holds it: here, the stand-in's python.exe)
        assert re.search(rf"another program, python[\w.]*\.exe \(process {pid}\), is already using it", said)
    suggested = int(re.search(r"'serve a website on port (\d+)' \(port \d+ is free now\)", said).group(1))
    assert suggested != port
    with socket.socket() as check:   # (the port suggested really is free)
        check.bind(("127.0.0.1", suggested))


def _listening_addresses(pid: int) -> set[str]:
    """Where a program listens, as netstat says: '127.0.0.1:8000', '[::1]:8000', '0.0.0.0:8000', ... (on Linux, as
    /proc/net/tcp and tcp6 say, for the sockets the program has open)"""
    if sys.platform.startswith("linux"):
        import ipaddress
        import os
        mine = set()
        for fd in Path(f"/proc/{pid}/fd").iterdir():
            target = os.readlink(fd)
            if target.startswith("socket:["):
                mine.add(target[8:-1])
        found = set()
        for table, six in (("/proc/net/tcp", False), ("/proc/net/tcp6", True)):
            for line in Path(table).read_text().splitlines()[1:]:
                parts = line.split()
                if parts[3] != "0A" or parts[9] not in mine:  # (0A: listening)
                    continue
                address, port = parts[1].split(":")
                raw = bytes.fromhex(address)
                raw = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))  # (each 4 bytes, little-endian)
                ip = ipaddress.ip_address(raw)
                found.add(f"[{ip}]:{int(port, 16)}" if six else f"{ip}:{int(port, 16)}")
        return found
    shown = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    shown += subprocess.run(["netstat", "-ano", "-p", "TCPv6"], capture_output=True, text=True).stdout
    return {parts[1] for parts in (line.split() for line in shown.splitlines())
            if len(parts) >= 5 and parts[3] == "LISTENING" and parts[4] == str(pid)}


def test_a_website_listens_only_on_this_computer(tmp_path):
    # (so Windows' firewall has nothing to ask about: other computers can't reach it)
    source = 'serve a website on port PORT\nwhen someone asks for /:\n    reply with "hi"\n'
    with website(source, tmp_path) as ask:
        assert ask("/").text == "hi"
        addresses = _listening_addresses(ask.running.pid)
    assert f"127.0.0.1:{ask.port}" in addresses
    assert addresses <= {f"127.0.0.1:{ask.port}", f"[::1]:{ask.port}"}, addresses


def test_sharing_a_website_with_the_whole_network_is_said_outright():
    # (not run here: listening on every address is what makes Windows' firewall ask)
    from alankar.reader.tree import ServeWebsite
    for sentence, everyone, folder in (("serve a website on port 8000 to the whole network", True, None),
                                       ("serve a website on port 8000 from the folder site to the whole network",
                                        True, "site"),
                                       ("serve a website on port 8000 from the folder site", False, "site"),
                                       ("serve a website on port 8000", False, None)):
        [serve] = [s for s in analyse(sentence + "\n").program.sentences if isinstance(s, ServeWebsite)]
        assert (serve.everyone, serve.folder) == (everyone, folder), sentence


def test_a_program_sends_records_and_text_to_a_website(tmp_path):
    site = """serve a website on port PORT
when someone sends a form to /book:
    reply with "Booked " joined with the form's guest joined with " for " joined with the form's nights
when someone sends a form to /echo:
    reply with request's body joined with " (" joined with request's method joined with ")"
"""
    with website(site, tmp_path) as ask:
        client = f"""booking is a booking with guest "Bea O'Brien" and nights 3
send booking to the page at "http://127.0.0.1:{ask.port}/book" and call it answer
show answer
send "plain words" to the page at "http://127.0.0.1:{ask.port}/echo"
show page
try to send booking to the page at "http://127.0.0.1:{ask.port}/nowhere"; if that fails:
    show "not there"
send booking to the page at "http://127.0.0.1:{ask.port}/nowhere"
"""
        exe = build(client, tmp_path / "client.exe").exe
        done = subprocess.run([str(exe)], capture_output=True, timeout=30)
    assert done.stdout.decode().splitlines() == ["Booked Bea O'Brien for 3", "plain words (POST)", "not there"]
    assert done.returncode == 1
    assert f"The page at 'http://127.0.0.1:{ask.port}/nowhere' answered with code 404." in done.stderr.decode()


def test_sending_nothing_or_a_sentence_is_explained():
    assert "Nothing can't be sent to a page" in problem('send nothing to the page at "http://127.0.0.1:1/x"\n')
    assert "address" in problem('send "hi" to the page at 5\n').lower() or "text" in problem(
        'send "hi" to the page at 5\n')

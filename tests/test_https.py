"""Alankar's own HTTP and HTTPS client, for programs built for Linux (alankar/bridges/internet), on Mbed TLS.

Its rules, each tested here against servers on this computer (with certificates made for the test by the openssl
command): an expired certificate, a certificate for another name, a self-signed certificate, a redirect from https
to http, a server that only speaks TLS 1.1, an answer too big and an answer that stops coming are all refused, with
a reason in plain English; and a certificate this computer doesn't trust is refused unless ALANKAR_CA_FILE names
it, which the program then says, each time it starts.

The reader of answers (http_answer.c) is fuzzed by itself (tests/http_answer_fuzz.c), on Windows and Linux."""

import base64
import contextlib
import hashlib
import http.server
import os
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import warnings
from pathlib import Path

import pytest

from alankar.compiler import build

HERE = Path(__file__).parent
INTERNET = HERE.parent / "alankar" / "bridges" / "internet"


# --- the reader of answers, fuzzed -------------------------------------------------------------------------------

def test_the_answer_reader_survives_fuzzing(tmp_path):
    """Hundreds of thousands of broken, cut-short and spliced answers: the reader never reads or writes past what
    it was given, gives the same body whole or in pieces, and decodes well-made chunks exactly."""
    from alankar.bridges.linux import zig
    exe = tmp_path / ("fuzz.exe" if sys.platform == "win32" else "fuzz")
    target = [] if sys.platform == "win32" else ["-target", "x86_64-linux-musl"]
    made = subprocess.run([*zig(), "cc", *target, "-O1", "-g", "-fsanitize=undefined", "-fsanitize-trap=undefined",
                           f"-I{INTERNET}", str(HERE / "http_answer_fuzz.c"), str(INTERNET / "http_answer.c"),
                           "-o", str(exe)], capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    for seed in (1, 2026):
        done = subprocess.run([str(exe), "150000", str(seed)], capture_output=True, text=True, timeout=600)
        assert done.returncode == 0 and done.stdout.startswith("ok 150000"), done.stdout + done.stderr
        heads, bodies = (int(n) for n in done.stdout.split("heads read: ")[1].rstrip(")\n").split(
            ", chunked bodies decoded: "))
        assert heads > 5000 and bodies > 5000  # (it reached well into both readers, not just their refusals)


# --- the client, against servers on this computer ------------------------------------------------------------------

def _ready() -> str | None:
    if not sys.platform.startswith("linux"):
        return "programs built for Linux run on Linux"
    from alankar.tools.install import mbedtls_installed
    if not mbedtls_installed():
        return "Mbed TLS isn't built: alankar install internet"
    if shutil.which("openssl") is None:
        return "the openssl command makes the test's certificates"
    said = subprocess.run(["openssl", "version"], capture_output=True, text=True).stdout.split()
    version = tuple(int(n) for n in said[1].split(".")[:2]) if len(said) > 1 and said[1][:1].isdigit() else (0, 0)
    if version < (3, 4):
        return (f"the test's expired certificate is made with 'openssl x509 -not_before', which needs OpenSSL 3.4 "
                f"(this computer has {' '.join(said[:2]) or 'an older one'})")
    return None


linux_only = pytest.mark.skipif(_ready() is not None, reason=_ready() or "")


def _openssl(*args, folder: Path) -> None:
    done = subprocess.run(["openssl", *args], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    """A certificate authority of the test's own, and certificates from it: good (localhost), expired, and for
    another name; and one for localhost that signed itself."""
    folder = tmp_path_factory.mktemp("certificates")
    key = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes"]
    _openssl("req", "-x509", *key, "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=Alankar test authority",
             "-days", "2", "-addext", "basicConstraints=critical,CA:TRUE",
             "-addext", "keyUsage=critical,keyCertSign,cRLSign", folder=folder)

    def signed(name: str, names: str, *dates):
        (folder / f"{name}.ext").write_text(f"subjectAltName={names}\nbasicConstraints=CA:FALSE\n")
        _openssl("req", *key, "-keyout", f"{name}.key", "-out", f"{name}.csr", "-subj", "/CN=test", folder=folder)
        _openssl("x509", "-req", "-in", f"{name}.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial",
                 "-out", f"{name}.pem", "-extfile", f"{name}.ext", *(dates or ("-days", "2")), folder=folder)

    signed("good", "DNS:localhost,IP:127.0.0.1")
    signed("expired", "DNS:localhost,IP:127.0.0.1", "-not_before", "20200101000000Z", "-not_after",
           "20210101000000Z")
    signed("elsewhere", "DNS:elsewhere.example")
    _openssl("req", "-x509", *key, "-keyout", "itself.key", "-out", "itself.pem", "-subj", "/CN=localhost",
             "-days", "2", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1", folder=folder)
    return folder


class Answers(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    plain_port = 0  # (the plain server's, for the redirect to http)

    def log_message(self, *args):
        pass

    def _send(self, code: int, body: bytes, *headers):
        self.send_response(code)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/hello":
            self._send(200, b"hello there")
        elif self.path == "/chunked":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            for piece in (b"in ", b"pieces;", b" all of it"):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
            self.wfile.write(b"0\r\n\r\n")
        elif self.path == "/to-http":
            self._send(302, b"", ("Location", f"http://127.0.0.1:{self.plain_port}/hello"))
        elif self.path == "/moved":
            self._send(301, b"", ("Location", "/hello"))
        elif self.path == "/huge":
            self.send_response(200)
            self.send_header("Content-Length", str(300 * 1024 * 1024))
            self.end_headers()
            self.wfile.write(b"x" * 1000)
        elif self.path == "/quiet":
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"a start, then nothing")
            self.wfile.flush()
            threading.Event().wait(8)
        elif self.path == "/live":
            self._live()
        else:
            self._send(404, b"no such page")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self._send(200, b"got: " + body + b" as " + self.headers.get("Content-Type", "").encode())

    def _live(self):
        """A live connection (WebSocket) that answers each message with 'echo: ' and it."""
        accept = base64.b64encode(hashlib.sha1(self.headers["Sec-WebSocket-Key"].encode() +
                                               b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()).decode()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True
        read = self.rfile.read
        while True:
            first, second = read(2)
            length = second & 0x7F
            if length == 126:
                length = struct.unpack(">H", read(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", read(8))[0]
            assert second & 0x80, "a client's frames are masked"
            mask = read(4)
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(read(length)))
            opcode = first & 0x0F
            if opcode == 8:
                self.wfile.write(bytes([0x88, len(data[:2])]) + data[:2])
                self.wfile.flush()
                return
            reply = b"echo: " + data
            self.wfile.write(bytes([0x81, len(reply)]) + reply)
            self.wfile.flush()


@contextlib.contextmanager
def serving(certificate: Path | None, key: Path | None, newest: ssl.TLSVersion | None = None, oldest=None):
    """A server on 127.0.0.1 (with TLS when given a certificate): its port."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answers)
    server.daemon_threads = True
    if certificate:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
        if newest:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)  # (TLS 1.0 and 1.1, offered to be refused)
                context.set_ciphers("DEFAULT:@SECLEVEL=0")
                context.minimum_version, context.maximum_version = oldest or newest, newest
        server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="module")
def servers(certificates):
    """Each kind of server, at once: {name: port}."""
    with contextlib.ExitStack() as stack:
        ports = {"plain": stack.enter_context(serving(None, None))}
        Answers.plain_port = ports["plain"]
        for name in ("good", "expired", "elsewhere", "itself"):
            ports[name] = stack.enter_context(serving(certificates / f"{name}.pem", certificates / f"{name}.key"))
        ports["tls 1.2"] = stack.enter_context(serving(certificates / "good.pem", certificates / "good.key",
                                                       ssl.TLSVersion.TLSv1_2))
        try:
            ports["tls 1.1"] = stack.enter_context(serving(certificates / "good.pem", certificates / "good.key",
                                                           ssl.TLSVersion.TLSv1_1, ssl.TLSVersion.TLSv1))
        except (ssl.SSLError, ValueError):
            ports["tls 1.1"] = None  # (this Python's OpenSSL has no TLS 1.1 left to offer)
        yield ports


@pytest.fixture(scope="module")
def get_page(tmp_path_factory):
    """A program for Linux that gets the page whose address is in address.txt, and shows it: run(address, trust)
    gives (its code, what it showed, what it said on its error output)."""
    folder = tmp_path_factory.mktemp("get")
    exe = build('read the file "address.txt" and call it address\nget the page at address and call it page\n'
                'show page\n', folder / "get", target="linux").exe

    def run(address: str, trust: Path | None = None, quiet: int | None = None):
        (folder / "address.txt").write_text(address, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("ALANKAR_CA_FILE", "ALANKAR_NET_QUIET_SECONDS")}
        if trust:
            env["ALANKAR_CA_FILE"] = str(trust)
        if quiet:
            env["ALANKAR_NET_QUIET_SECONDS"] = str(quiet)
        done = subprocess.run([str(exe)], cwd=folder, env=env, capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout, done.stderr

    return run


@linux_only
def test_a_trusted_certificate_gets_the_page_and_says_whose_certificates_it_trusts(get_page, servers, certificates):
    code, shown, said = get_page(f"https://localhost:{servers['good']}/hello", certificates / "ca.pem")
    assert (code, shown) == (0, "hello there\n"), said
    assert f"trusts only the certificates in {certificates / 'ca.pem'} (ALANKAR_CA_FILE)" in said
    code, shown, said = get_page(f"https://127.0.0.1:{servers['good']}/chunked", certificates / "ca.pem")
    assert (code, shown) == (0, "in pieces; all of it\n"), said
    code, shown, said = get_page(f"https://localhost:{servers['tls 1.2']}/moved", certificates / "ca.pem")
    assert (code, shown) == (0, "hello there\n"), said  # (TLS 1.2, and a redirect to https)


@linux_only
def test_plain_http_still_works(get_page, servers):
    code, shown, said = get_page(f"http://127.0.0.1:{servers['plain']}/hello")
    assert (code, shown) == (0, "hello there\n"), said
    assert "ALANKAR_CA_FILE" not in said


@linux_only
@pytest.mark.parametrize("server, why", [
    ("expired", "its certificate has expired"),
    ("elsewhere", "its certificate is for a different name"),
    ("itself", "its certificate isn't signed by anyone this computer trusts (it may have signed it itself)"),
])
def test_a_certificate_that_cant_be_trusted_is_refused(get_page, servers, certificates, server, why):
    address = f"https://localhost:{servers[server]}/hello"
    code, shown, said = get_page(address, certificates / "ca.pem")
    assert code == 1 and shown == ""
    assert (f"I couldn't get the page at '{address}': localhost's identity couldn't be checked: {why}. Nothing "
            f"was sent to it, as anyone could be pretending to be it.") in said


@linux_only
def test_this_computers_own_trust_is_used_and_cant_be_turned_off(get_page, servers):
    """Without ALANKAR_CA_FILE, Ubuntu's own certificates are the only ones trusted: the test's authority isn't
    among them."""
    code, shown, said = get_page(f"https://localhost:{servers['good']}/hello")
    assert code == 1 and "isn't signed by anyone this computer trusts" in said
    assert "ALANKAR_CA_FILE" not in said


@linux_only
def test_a_redirect_from_https_to_http_is_refused(get_page, servers, certificates):
    code, shown, said = get_page(f"https://localhost:{servers['good']}/to-http", certificates / "ca.pem")
    assert code == 1 and shown == ""
    assert (f"it sent me on to 'http://127.0.0.1:{servers['plain']}/hello', which isn't secure (http, not https), "
            f"so I didn't go there.") in said


def _speaks_old_tls(port: int) -> bool:
    """Does the server really finish a TLS 1.1 handshake (with a client that allows it)? Then a refusal is the
    client's rule, not a server that can't talk at all."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        context.set_ciphers("DEFAULT:@SECLEVEL=0")
        context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_1
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, \
                    context.wrap_socket(raw) as tls:
                return tls.version() == "TLSv1.1"
        except (ssl.SSLError, OSError):
            return False


@linux_only
def test_tls_older_than_1_2_is_refused(get_page, servers, certificates):
    if servers["tls 1.1"] is None or not _speaks_old_tls(servers["tls 1.1"]):
        pytest.skip("this Python's OpenSSL can't offer TLS 1.1 to be refused")
    code, shown, said = get_page(f"https://localhost:{servers['tls 1.1']}/hello", certificates / "ca.pem")
    assert code == 1 and shown == ""
    assert ("only offers an old version of TLS (older than 1.2)" in said
            or "couldn't agree on a safe way to connect" in said), said


@linux_only
def test_answers_have_limits(get_page, servers, certificates):
    code, _, said = get_page(f"https://localhost:{servers['good']}/huge", certificates / "ca.pem")
    assert code == 1 and "its answer is bigger than 256 MB, more than a program takes" in said
    code, _, said = get_page(f"http://127.0.0.1:{servers['plain']}/quiet", quiet=2)
    assert code == 1 and "127.0.0.1 stopped answering (nothing came for a while)" in said


@linux_only
def test_a_program_sends_to_a_page_and_talks_live_over_https(tmp_path, servers, certificates):
    port = servers["good"]
    source = (f'send "a note" to the page at "https://localhost:{port}/note" and call it said\nshow said\n'
              f'open a live connection to "wss://localhost:{port}/live" and call it chat\n'
              'send "hello" to chat\n'
              'when a message arrives from chat:\n    show message\n    close chat\n')
    exe = build(source, tmp_path / "talk", target="linux").exe
    env = {**os.environ, "ALANKAR_CA_FILE": str(certificates / "ca.pem")}
    done = subprocess.run([str(exe)], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout == "got: a note as text/plain; charset=utf-8\necho: hello\n"


@linux_only
def test_a_live_connection_to_an_untrusted_server_is_refused(tmp_path, servers, certificates):
    address = f"wss://localhost:{servers['expired']}/live"
    exe = build(f'open a live connection to "{address}" and call it chat\nsend "hello" to chat\n',
                tmp_path / "talk", target="linux").exe
    env = {**os.environ, "ALANKAR_CA_FILE": str(certificates / "ca.pem")}
    done = subprocess.run([str(exe)], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1
    assert (f"I couldn't open a live connection to '{address}': localhost's identity couldn't be checked: its "
            f"certificate has expired.") in done.stderr

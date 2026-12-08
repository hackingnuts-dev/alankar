"""`alankar bench --web`: the web speed test. The booking website written in Alankar (examples/booking/booking.alk,
serving the page booking_page.alk built for the web) against the same website written in C++ (bench/booking.cpp),
built twice, as in the main speed test: with cl /O2 (as the web bridge is), and with clang++ -O3 -march=native
(Zig's clang, when the ziglang package is installed). All on 127.0.0.1.

Before anything is timed, the two are given the same requests (bookings made, refused and cancelled) and must give
the same answers, byte for byte; then each is given the same 200 bookings. The load generator (bench/load.c) then
asks one address again and again over many connections at once (each kept open, as a browser does) for some
seconds, and counts the answers: requests a second, and how long answers took. The servers take turns, and the
best run of each counts.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import BuildError
from .bench import (microsofts_objects, BENCH_DIR, CLANG_FLAGS, TARGET, bench_folder, build_clang, build_cpp, clang, machine,
                    _msvc_environment, speed_test_about)

EXAMPLE = BENCH_DIR.parent / "examples" / "booking"
SECONDS = 5
CONNECTIONS = 32
BOOKINGS = 200
ADDRESSES = [  # (address, what answering it takes)
    ("/list", "every booking, read from the file, sorted by night, as lines of text"),
    ("/bookings", "the same, as JSON"),
    ("/all", "the same, filled into the page all.html (each value made safe)"),
    ("/", "the page's index.html, a file from the folder (answered on the connection's own thread)"),
]
ROOMS = ["Garden", "Harbour", "Loft"]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@microsofts_objects
def build_load(exe: Path) -> None:
    cl, env = _msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/MT", str(BENCH_DIR / "load.c"), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}"], capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build load.c:\n{done.stdout}{done.stderr}".strip())


@dataclass
class Server:
    name: str
    command: list[str]
    port: int
    env: dict
    cwd: Path
    process: subprocess.Popen | None = None
    clang: "Server | None" = None  # (on Alankar's: the clang C++ server, when there is one)
    runs: dict = field(default_factory=dict)  # address -> [load.exe's results]

    def start(self) -> None:
        self.process = subprocess.Popen(self.command, cwd=self.cwd, env=self.env, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE)
        for _ in range(500):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                return
            except OSError:
                if self.process.poll() is not None:
                    raise RuntimeError(f"The {self.name} website didn't start:\n"
                                       + self.process.stderr.read().decode("utf-8", "replace"))
                time.sleep(0.02)
        raise RuntimeError(f"The {self.name} website didn't start listening.")

    def stop(self) -> None:
        if self.process:
            self.process.kill()
            self.process.communicate(timeout=10)
            self.process = None

    def ask(self, path: str, form: dict | None = None) -> tuple[int, str, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            if form is None:
                connection.request("GET", path)
            else:
                connection.request("POST", path, body=urllib.parse.urlencode(form),
                                   headers={"Content-Type": "application/x-www-form-urlencoded"})
            answer = connection.getresponse()
            return answer.status, answer.getheader("Content-Type"), answer.read()
        finally:
            connection.close()

    def best(self, address: str) -> dict:
        return max(self.runs[address], key=lambda run: run["per_second"])


# The same requests for both, answered the same way: bookings made, refused (a taken room, a room that isn't
# there, no name, a night that isn't one) and cancelled, with text that must be kept and shown safely.
SCRIPT = [
    ("/book", {"guest": "Asha", "room": "Garden", "night": "2026-12-24"}),
    ("/book", {"guest": "  Bea O'Brien <b>&</b> \"Ö\" ", "room": "Loft", "night": "2026-12-23"}),
    ("/book", {"guest": "Ravi", "room": "Garden", "night": "2026-12-24"}),
    ("/book", {"guest": "Ravi", "room": "Attic", "night": "2026-12-24"}),
    ("/book", {"guest": " ", "room": "Loft", "night": "2026-12-24"}),
    ("/book", {"guest": "Ravi", "room": "Loft", "night": "Christmas"}),
    ("/list", None), ("/bookings", None), ("/all", None),
    ("/cancel", {"code": "9"}), ("/cancel", {"code": "1"}), ("/cancel", {"code": "one"}),
    ("/book", {"guest": "Ravi", "room": "Garden", "night": "2026-12-24"}),
    ("/list", None), ("/bookings", None), ("/all", None), ("/", None), ("/nothing", None),
]


def filling() -> list[tuple[str, dict]]:
    """BOOKINGS bookings on different nights (nights given out of order, so sorting has work to do)."""
    made = []
    for i in range(BOOKINGS):
        day = (i * 37) % 300
        night = f"2027-{1 + day // 28:02d}-{1 + day % 28:02d}"
        made.append(("/book", {"guest": f"Guest number {i} & family", "room": ROOMS[i % 3], "night": night}))
    return made


def check_the_same(alankar: Server, others, requests) -> list[str]:
    """The differences between Alankar's answers and each other server's (none, if they are the same server)."""
    if isinstance(others, Server):
        others = [others]
    differ = []
    for path, form in requests:
        a = alankar.ask(path, form)
        for other in others:
            c = other.ask(path, form)
            if a != c:
                differ.append(f"{'POST' if form else 'GET'} {path} {form or ''}: Alankar answered {a[0]} "
                              f"{a[2][:200]!r}, {other.name} {c[0]} {c[2][:200]!r}")
    return differ


def load(exe: Path, server: Server, address: str, seconds: int, connections: int) -> dict:
    done = subprocess.run([str(exe), str(server.port), str(seconds), str(connections), address],
                          capture_output=True, text=True, timeout=seconds + 60)
    if done.returncode != 0 or not done.stdout.strip():
        raise RuntimeError(f"load.exe didn't work:\n{done.stdout}{done.stderr}")
    result = json.loads(done.stdout.strip().splitlines()[-1])
    result["said"] = done.stderr.strip()
    return result


def run(runs: int, seconds: int = SECONDS, connections: int = CONNECTIONS, progress=lambda message: None,
        with_clang: bool = True):
    """(alankar, msvc, differences), and clang's server as alankar.clang (None without clang)."""
    from ..backend.web import build_for_web
    from ..compiler import build
    with bench_folder("web") as work:
        work = Path(work)
        for name in ("booking.alk", "booking_page.alk", "all.html"):
            shutil.copy(EXAMPLE / name, work / name)
        progress("Building the load generator, and the C++ website (cl /O2)...")
        build_load(work / "load.exe")
        build_cpp(BENCH_DIR / "booking.cpp", work / "booking_cpp.exe")
        use_clang = with_clang and clang() is not None
        if use_clang:
            progress("Building the C++ website again with clang++ " + " ".join(CLANG_FLAGS) + "...")
            build_clang(BENCH_DIR / "booking.cpp", work / "booking_clang.exe", libraries=("ws2_32",))
        progress("Building the Alankar page (for the web) and website (LLVM level 3)...")
        page = work / "booking_page.alk"
        build_for_web(page.read_text(encoding="utf-8"), page, work / "booking_page_web")
        site = work / "booking.alk"
        alankar_port, cpp_port, clang_port = free_port(), free_port(), free_port()
        source = site.read_text(encoding="utf-8").replace("port 8000", f"port {alankar_port}")
        site.write_text(source, encoding="utf-8")
        build(source, work / "booking.exe", optimise=3, about=speed_test_about(), path=site, for_this_computer=True)
        env = {k: v for k, v in os.environ.items() if k != "ALANKAR_DATABASE"}
        alankar = Server("Alankar", [str(work / "booking.exe")], alankar_port,
                         {**env, "ALANKAR_WEB_QUIET": "1", "ALANKAR_DATABASE": f"file:{work / 'alankar.data'}"}, work)
        cpp = Server("C++", [str(work / "booking_cpp.exe"), str(cpp_port), str(work / "booking_page_web"),
                             str(work / "cpp.data")], cpp_port, env, work)
        clang_server = (Server("clang C++", [str(work / "booking_clang.exe"), str(clang_port),
                                             str(work / "booking_page_web"), str(work / "clang.data")],
                               clang_port, env, work) if use_clang else None)
        alankar.clang = clang_server
        others = [cpp] + ([clang_server] if clang_server else [])
        servers = [alankar] + others
        try:
            for server in servers:
                server.start()
            progress("Checking they all give the same answers...")
            differ = check_the_same(alankar, others, SCRIPT)
            if not differ:
                differ = check_the_same(alankar, others, filling() + [(a, None) for a, _ in ADDRESSES])
            if differ:
                return alankar, cpp, differ
            for address, _ in ADDRESSES:  # (a short run each, so all are warmed up)
                for server in servers:
                    load(work / "load.exe", server, address, 1, connections)
            for i in range(runs):
                for address, _ in ADDRESSES:
                    for server in servers:
                        result = load(work / "load.exe", server, address, seconds, connections)
                        server.runs.setdefault(address, []).append(result)
                    progress(f"Run {i + 1} of {runs}, {address}: " + ", ".join(
                        f"{server.name} {server.runs[address][-1]['per_second']:,.0f}" for server in servers)
                             + " a second")
        finally:
            for server in servers:
                server.stop()
    return alankar, cpp, []


def report(alankar: Server, cpp: Server, runs: int, seconds: int, connections: int) -> str:
    clang_server = alankar.clang
    servers = [alankar, cpp] + ([clang_server] if clang_server else [])
    built = "cl /O2" + (f", and clang++ {' '.join(CLANG_FLAGS)}" if clang_server else "")
    lines = [
        f"Web speed test on {machine()}: the booking website (examples/booking) in Alankar and in C++ "
        f"(bench/booking.cpp, {built}), on 127.0.0.1, with {BOOKINGS} bookings kept; bench/load.c asks one address "
        f"over {connections} connections at once (each kept open) for {seconds} seconds; the best of {runs} runs each.",
        "",
    ]
    if clang_server:
        lines += [
            "| Address | What answering it takes | Alankar, a second | MSVC C++, a second | clang C++, a second "
            "| Alankar / MSVC | Alankar / clang | Alankar 99% within | MSVC 99% within | clang 99% within |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    else:
        lines += [
            "| Address | What answering it takes | Alankar, a second | C++, a second | Alankar / C++ "
            "| Alankar 99% within | C++ 99% within |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    ratios, clang_ratios = [], []
    for address, what in ADDRESSES:
        a, c = alankar.best(address), cpp.best(address)
        ratio = a["per_second"] / c["per_second"]
        ratios.append(ratio)
        if clang_server:
            k = clang_server.best(address)
            clang_ratio = a["per_second"] / k["per_second"]
            clang_ratios.append(clang_ratio)
            lines.append(f"| `{address}` | {what} | {a['per_second']:,.0f} | {c['per_second']:,.0f} | "
                         f"{k['per_second']:,.0f} | {ratio:.2f} | {clang_ratio:.2f} | {a['p99_ms']:.2f} ms | "
                         f"{c['p99_ms']:.2f} ms | {k['p99_ms']:.2f} ms |")
        else:
            lines.append(f"| `{address}` | {what} | {a['per_second']:,.0f} | {c['per_second']:,.0f} | {ratio:.2f} | "
                         f"{a['p99_ms']:.2f} ms | {c['p99_ms']:.2f} ms |")
    wrong = sum(run["wrong"] for server in servers for each in server.runs.values() for run in each)
    target = 1 / TARGET

    def verdict(against: str, values: list[float]) -> str:
        lowest = min(values)
        return (f"Against {against}, Alankar answers {lowest:.2f} times as many requests a second at its lowest "
                + (f"(the target is at least {target:.2f}: met)." if lowest >= target
                   else f"(the target is at least {target:.2f}: NOT met)."))

    lines += [
        "",
        f"All gave the same answers, byte for byte, to the same {len(SCRIPT)} requests (bookings made, refused and "
        f"cancelled) and to every address above, before they were timed.",
        verdict("Microsoft C++ (cl /O2)", ratios),
    ]
    if clang_server:
        lines.append(verdict(f"clang C++ ({' '.join(CLANG_FLAGS)})", clang_ratios))
    lines.append("No request went wrong." if wrong == 0 else f"PROBLEM: {wrong} requests went wrong.")
    return "\n".join(lines)


def _lowest(alankar: Server, other: Server) -> float:
    return min(alankar.best(a)["per_second"] / other.best(a)["per_second"] for a, _ in ADDRESSES)


def main(runs: int = 3, markdown: Path | None = None, seconds: int = SECONDS, connections: int = CONNECTIONS) -> int:
    alankar, cpp, differ = run(runs, seconds, connections,
                               progress=lambda message: print(message, file=sys.stderr, flush=True))
    if differ:
        print("The two websites don't give the same answers, so they can't be compared:\n" + "\n".join(differ))
        return 1
    text = report(alankar, cpp, runs, seconds, connections)
    print(text)
    if markdown:
        markdown.write_text("# Web speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8", newline="\n")
    lowest = min([_lowest(alankar, cpp)] + ([_lowest(alankar, alankar.clang)] if alankar.clang else []))
    servers = [alankar, cpp] + ([alankar.clang] if alankar.clang else [])
    wrong = sum(run["wrong"] for server in servers for each in server.runs.values() for run in each)
    return 0 if lowest >= 1 / TARGET and wrong == 0 else 1

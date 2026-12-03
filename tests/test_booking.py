"""The phase 8 milestone: a small booking web app written entirely in Alankar (examples/booking): a website
(booking.alk) that keeps its bookings in a database, a page (booking_page.alk, built for the web and served by the
website) that books and cancels, and a page filled in on the website (all.html). The website runs here for real,
on 127.0.0.1, and the page runs in Node with Node's own fetch, asking it."""

import contextlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.parse
from pathlib import Path

import pytest

from alankar.backend.web import build_for_web
from alankar.compiler import build

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "booking"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The page built for the web, then the website (on a free port) that serves it."""
    folder = tmp_path_factory.mktemp("booking")
    for name in ("booking.alk", "booking_page.alk", "all.html"):
        shutil.copy(EXAMPLE / name, folder / name)
    page_source = (folder / "booking_page.alk").read_text(encoding="utf-8")
    page = build_for_web(page_source, folder / "booking_page.alk", folder / "booking_page_web")
    port = free_port()
    site = folder / "booking.alk"
    source = site.read_text(encoding="utf-8").replace("port 8000", f"port {port}")
    site.write_text(source, encoding="utf-8")
    exe = build(source, folder / "booking.exe", path=site).exe
    return folder, exe, port, page


@contextlib.contextmanager
def running(built, database: str | None = None):
    folder, exe, port, _ = built
    env = {**os.environ, "ALANKAR_WEB_QUIET": "1"}
    env.pop("ALANKAR_DATABASE", None)
    if database:
        env["ALANKAR_DATABASE"] = database
    website = subprocess.Popen([str(exe)], cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(250):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                assert website.poll() is None, website.communicate()
                time.sleep(0.02)
        yield Asker(port)
    finally:
        website.kill()
        website.communicate(timeout=10)


class Asker:
    def __init__(self, port: int):
        self.port = port

    def __call__(self, path: str, form: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        if form is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, body=urllib.parse.urlencode(form),
                               headers={"Content-Type": "application/x-www-form-urlencoded"})
        answer = connection.getresponse()
        text = answer.read().decode("utf-8", errors="replace")
        connection.close()
        return answer.status, text


def _fresh(built, name: str) -> str:
    folder = built[0]
    for old in folder.glob(name + "*"):
        old.unlink()
    return str(folder / name)


@pytest.mark.parametrize("store", ["file", "sqlite"])
def test_the_website_books_refuses_lists_and_cancels(built, store):
    path = _fresh(built, f"bookings_{store}")
    with running(built, f"{store}:{path}") as ask:
        assert ask("/book", {"guest": "Asha", "room": "Garden", "night": "2026-12-24"}) == (
            200, "Booked: Asha, the Garden room, 2026-12-24 (booking 1).")
        assert ask("/book", {"guest": "  Bea O'Brien ", "room": "Loft", "night": "2026-12-23"}) == (
            200, "Booked: Bea O'Brien, the Loft room, 2026-12-23 (booking 2).")
        assert ask("/book", {"guest": "Ravi", "room": "Garden", "night": "2026-12-24"}) == (
            400, "The Garden room is taken that night.")
        assert ask("/book", {"guest": "Ravi", "room": "Attic", "night": "2026-12-24"}) == (
            400, "There is no room called Attic.")
        assert ask("/book", {"guest": " ", "room": "Loft", "night": "2026-12-24"}) == (
            400, "Please give the guest's name.")
        assert ask("/book", {"guest": "Ravi", "room": "Loft", "night": "Christmas"}) == (
            400, "Give the night as year-month-day, such as 2026-12-24.")
        assert ask("/list") == (200, "2: 2026-12-23, Loft, Bea O'Brien\n1: 2026-12-24, Garden, Asha\n")
        status, listed = ask("/bookings")
        assert json.loads(listed) == [
            {"code": 2, "guest": "Bea O'Brien", "room": "Loft", "night": "2026-12-23"},
            {"code": 1, "guest": "Asha", "room": "Garden", "night": "2026-12-24"}]
        status, page = ask("/all")
        assert "<h1>Every booking (2)</h1>" in page and "<td>Bea O&#39;Brien</td>" in page
        assert ask("/cancel", {"code": "9"}) == (404, "There is no booking 9.")
        assert ask("/cancel", {"code": "one"}) == (404, "There is no booking one.")
        assert ask("/cancel", {"code": "1"}) == (200, "Booking 1 is cancelled.")
        assert ask("/book", {"guest": "Ravi", "room": "Garden", "night": "2026-12-24"}) == (
            200, "Booked: Ravi, the Garden room, 2026-12-24 (booking 3).")
    with running(built, f"{store}:{path}") as ask:  # the bookings outlive the website
        assert ask("/list") == (200, "2: 2026-12-23, Loft, Bea O'Brien\n3: 2026-12-24, Garden, Ravi\n")
        assert ask("/book", {"guest": "Asha", "room": "Loft", "night": "2026-12-23"})[0] == 400


@pytest.mark.skipif(shutil.which("node") is None, reason="Node runs the page")
def test_the_page_books_and_cancels_through_the_website(built):
    from test_web_page import find, run_page, texts

    def listed(page) -> list:
        return texts(list(find(page["body"], "select"))[1])
    _fresh(built, "booking.data")
    with running(built) as ask:
        ask("/book", {"guest": "Asha", "room": "Garden", "night": "2026-12-24"})
        base = f"http://127.0.0.1:{ask.port}/"
        actions = [["type", "input", 0, "Bea"], ["choose", "select", 0, 2], ["type", "input", 1, "2026-12-20"],
                   ["click", "button", 0],
                   ["type", "input", 0, "Ravi"], ["choose", "select", 0, 0], ["type", "input", 1, "2026-12-24"],
                   ["click", "button", 0]]
        page, said, _ = run_page(built[0], "", actions, answers="real", made=built[3], base=base)
        shown = texts(page["body"])
        assert said == ""
        assert "That booking didn't go through: check the name, the room and the night, and that the room is " \
               "free." in shown
        assert listed(page) == ["2: 2026-12-20, Loft, Bea", "1: 2026-12-24, Garden, Asha"]
        assert ask("/list")[1] == "2: 2026-12-20, Loft, Bea\n1: 2026-12-24, Garden, Asha\n"
        cancel = [["choose", "select", 1, 1], ["click", "button", 1]]
        page, said, _ = run_page(built[0], "", cancel, answers="real", made=built[3], base=base)
        shown = texts(page["body"])
        assert "Booking 1 is cancelled." in shown and listed(page) == ["2: 2026-12-20, Loft, Bea"]
        assert ask("/list")[1] == "2: 2026-12-20, Loft, Bea\n"
        assert page["asked"][0] == base + "list"


def test_the_page_is_served_by_the_website(built):
    with running(built) as ask:
        status, index = ask("/")
        assert status == 200 and "<title>booking page</title>" in index
        assert ask("/booking_page.wasm")[0] == 200

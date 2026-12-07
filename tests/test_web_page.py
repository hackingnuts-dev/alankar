"""Pages written in Alankar ('alankar build for web' of a program with a window): its controls become the page's
elements, its 'when ... is clicked:' steps run in the browser (WebAssembly, waiting for each click through JSPI),
scrolling gives parallax, and 'get the page at' and 'send ... to the page at' use the browser's fetch.

The tests run the built page's own scripts in Node, on a small stand-in for the browser's document."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from alankar.backend.web import build_for_web, page_functions
from alankar.compiler import build
from alankar.errors import AlankarError

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node runs the WebAssembly in these tests")

# The page's scripts, on a stand-in document: each action ([what, tag, which one of that tag, ...]) is done once
# the program waits for the next one; then the page is written out as JSON.
RUN_PAGE = r"""
const fs = require('fs');
const [, , shimFile, pageFile, wasmFile, actionsJson, filesJson, answersJson] = process.argv;
const Alankar = require(shimFile), AlankarPage = require(pageFile);
const made = [];
class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentNode = null; this.style = {};
    this.attributes = {}; this.listeners = {}; this.own = ''; this.value = ''; this.className = '';
    this.hidden = false; this.selectedIndex = -1;
    this.classList = { add: (c) => { const all = new Set(this.className.split(' ').filter(Boolean)); all.add(c);
                                     this.className = [...all].join(' '); } };
    made.push(this);
  }
  get firstChild() { return this.children[0] || null; }
  get options() { return this.children.filter((c) => c.tagName === 'OPTION'); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  insertBefore(c, before) { c.parentNode = this; this.children.splice(this.children.indexOf(before), 0, c); return c; }
  removeChild(c) { this.children.splice(this.children.indexOf(c), 1); c.parentNode = null; return c; }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  addEventListener(type, f) { (this.listeners[type] = this.listeners[type] || []).push(f); }
  dispatch(type) { for (const f of this.listeners[type] || []) f({ type }); }
  get textContent() { return this.children.length ? this.children.map((c) => c.textContent).join('') : this.own; }
  set textContent(v) { this.children = []; this.own = String(v); }
}
const document = { body: new Element('body'), title: '', createElement: (tag) => new Element(tag) };
const window = { scrollY: 0, listeners: {}, addEventListener(type, f) { (this.listeners[type] = this.listeners[type] || []).push(f); } };
function shown(e) {
  const out = { tag: e.tagName.toLowerCase() };
  if (e.className) out.class = e.className;
  if (e.hidden) out.hidden = true;
  if (e.tagName === 'INPUT') out.value = e.value;
  if (e.tagName === 'IMG') out.src = e.src.length > 60 ? e.src.slice(0, 60) + '...' : e.src;
  if (e.style.transform) out.transform = e.style.transform;
  if (e.style.maxWidth) out.maxWidth = e.style.maxWidth;
  if (e.children.length) out.children = e.children.map(shown);
  else if (e.own) out.text = e.own;
  return out;
}
let inflight = 0;  // (fetches not yet answered: the page is settled once there are none for a while)
const pause = (ms) => new Promise((done) => setTimeout(done, ms));
const settle = async () => {
  for (let quiet = 0; quiet < 2;) { await pause(40); quiet = inflight ? 0 : quiet + 1; }
};
const answers = JSON.parse(answersJson || '{}');
const asked = [];
const io = {
  write: (text, problem) => process.stdout.write((problem ? 'PROBLEM: ' : 'SHOWN: ') + text),
  ask: () => null,
  page: { bridge: AlankarPage, document, window, files: JSON.parse(filesJson),
          base: process.env.PAGE_BASE || 'http://127.0.0.1:8000/shop/',
          fetch: answers === 'real' ? async (address, options) => {
            asked.push(address); inflight++;
            try { return await fetch(address, options); } finally { inflight--; } } :
          async (address, options) => {
            const key = options ? options.method + ' ' + address : address;
            asked.push(options ? [key, options.headers['Content-Type'], options.body] : address);
            await new Promise((done) => setTimeout(done, 2));
            if (!(key in answers)) throw new TypeError('Failed to fetch');
            const [status, text] = answers[key]; return { status, text: async () => text }; } },
};
(async () => {
  const running = Alankar.run(fs.readFileSync(wasmFile), io);
  let ended = null;
  running.then((code) => { ended = code; }, (e) => { ended = 'error: ' + e.message; });
  await settle();
  for (const [what, tag, which, value] of JSON.parse(actionsJson)) {
    if (what === 'scroll') { window.scrollY = tag; for (const f of window.listeners.scroll || []) f(); await settle(); continue; }
    // (a page still starting, with nothing asked of the website yet, may not have made it: up to 10 s for it)
    const find = () => made.filter((e) => e.tagName === tag.toUpperCase() && e.parentNode)[which];
    for (let waited = 0; !find() && waited < 10000; waited += 20) await pause(20);
    const element = find();
    if (!element) throw new Error(`no ${tag} number ${which} on the page to ${what}, after 10 seconds`);
    if (what === 'click') element.dispatch('click');
    if (what === 'type') { element.value = value; element.dispatch('input'); }
    if (what === 'choose') { element.selectedIndex = value; element.dispatch('change'); }
    await settle();
  }
  console.log('\nPAGE ' + JSON.stringify({ title: document.title, body: shown(document.body), ended, asked }));
  process.exit(0);
})();
"""


def run_page(tmp_path: Path, source: str, actions=(), files: dict | None = None, answers=None, made=None,
             base: str | None = None):
    """Build the page (unless made is given: a WebBuild already made) and run it in Node. answers: what the
    stand-in fetch answers, by address ("POST address" for what is sent), or "real" for Node's own fetch, with
    relative addresses from base."""
    if made is None:
        program = tmp_path / "page.alk"
        program.write_text(source, encoding="utf-8")
        for name, data in (files or {}).items():
            (tmp_path / name).write_bytes(data)
        made = build_for_web(source, program, tmp_path / "page_web")
    runner = tmp_path / "run_page.js"
    runner.write_text(RUN_PAGE, encoding="utf-8")
    page_html = made.page.read_text(encoding="utf-8")
    held = json.loads(page_html.split("const files = ", 1)[1].split(";\n", 1)[0])
    done = subprocess.run(["node", "--no-warnings", str(runner), str(made.folder / "alankar.js"),
                           str(made.folder / "alankar_page.js"), str(made.wasm), json.dumps(list(actions)),
                           json.dumps(held), json.dumps(answers or {})],
                          capture_output=True, text=True, encoding="utf-8", timeout=60,
                          env={**os.environ, **({"PAGE_BASE": base} if base else {})})
    assert "PAGE " in done.stdout, done.stdout + done.stderr
    said, page = done.stdout.rsplit("\nPAGE ", 1)
    return json.loads(page), said, made


def texts(element) -> list:
    """Every piece of text on the page, in order (a text box's typed text too)."""
    if "children" in element:
        return [t for child in element["children"] for t in texts(child)]
    return [element.get("text", element.get("value", ""))] if ("text" in element or "value" in element) else []


def find(element, tag):
    if element["tag"] == tag:
        yield element
    for child in element.get("children", []):
        yield from find(child, tag)


BAKERY = """create a window called Bakery, 720 by 500
add a picture called hills showing "hills.svg"
add a heading called welcome showing "Fresh bread every morning"
add a heading called specials
add a label called intro showing "Scroll down, and the hills move at half speed."
add a text box called guest
add a button called order showing "Order a loaf"
add a list called orders
add a label called answer
when Bakery is scrolled:
    set hills's offset to Bakery's scroll times 0.5
when order is clicked:
    add guest's text joined with ": one loaf" to orders
    set answer's text to "Orders so far: " joined with the length of orders's items
when orders is chosen:
    set answer's text to "You chose " joined with orders's choice
"""
HILLS = b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="3"><rect width="8" height="3"/></svg>'


def test_a_window_becomes_a_page_and_its_steps_run_in_the_browser(tmp_path):
    page, said, made = run_page(tmp_path, BAKERY, [
        ["type", "input", 0, "Asha"], ["click", "button", 0], ["type", "input", 0, "Ravi"], ["click", "button", 0],
        ["choose", "select", 0, 1], ["scroll", 400]], files={"hills.svg": HILLS})
    assert page["title"] == "Bakery" and page["ended"] is None  # (the page waits for the next click)
    [window] = page["body"]["children"]
    assert window["class"] == "alankar-window" and window["maxWidth"] == "720px"
    [picture] = find(window, "img")
    assert picture["src"].startswith("data:image/svg+xml;base64,")  # (held in the page)
    assert picture["transform"] == "translateY(200px)"  # parallax: half of the 400 points scrolled
    assert [h["text"] for h in find(window, "h2")] == ["Fresh bread every morning", "Specials"]
    assert [o["text"] for o in find(window, "option")] == ["Asha: one loaf", "Ravi: one loaf"]
    assert texts(window)[-1] == "You chose Ravi: one loaf"
    [button] = find(window, "button")
    assert button["text"] == "Order a loaf"
    assert said == ""


def test_menus_rows_of_buttons_clearing_and_closing(tmp_path):
    source = """create a window called calc showing "Adder"
add a menu called file with clear and quit
add a text box called display
add a row of buttons showing "1", "2" and "3"
add a label called log
when a button is clicked:
    set display's text to display's text joined with button
when clear is clicked:
    clear display
    set log's text to "cleared"
when quit is clicked:
    close calc
show "goodbye"
"""
    page, said, _ = run_page(tmp_path, source, [
        ["click", "button", 2], ["click", "button", 3], ["click", "button", 4], ["click", "button", 2]])
    [window] = page["body"]["children"]
    assert [i["text"] for i in find(window, "button")] == ["Clear", "Quit", "1", "2", "3"]
    assert next(find(window, "input"))["value"] == "1231"
    page, said, _ = run_page(tmp_path, source, [["click", "button", 2], ["click", "button", 0], ["click", "button", 1]])
    assert page["ended"] == 0 and page["body"].get("children") is None  # (quit: the window closed, the program ended)
    assert said == "SHOWN: goodbye\n"


def test_a_page_gets_pages_from_its_website(tmp_path):
    source = """create a window called shop
add a button called load showing "Load the orders"
add a label called got
when load is clicked:
    orders is "none"
    try to get the page at "/orders" and call it orders; if that fails:
        show "no orders"
    set got's text to "Orders: " joined with orders
    try to get the page at "missing" and call it nothing_here; if that fails:
        show "nothing there"
"""
    page, said, _ = run_page(tmp_path, source, [["click", "button", 0]],
                             answers={"http://127.0.0.1:8000/orders": [200, '["tea"]'],
                                      "http://127.0.0.1:8000/shop/missing": [404, "no"]})
    assert texts(page["body"])[-1] == 'Orders: ["tea"]'
    assert page["asked"] == ["http://127.0.0.1:8000/orders", "http://127.0.0.1:8000/shop/missing"]
    assert said == "SHOWN: nothing there\n"
    page, said, _ = run_page(tmp_path, source, [["click", "button", 0]], answers={})
    assert said == "SHOWN: no orders\nSHOWN: nothing there\n"
    untried = source.replace('try to get the page at "missing" and call it nothing_here; if that fails:\n'
                             '        show "nothing there"\n', 'get the page at "missing"\n')
    page, said, _ = run_page(tmp_path, untried, [["click", "button", 0]],
                             answers={"http://127.0.0.1:8000/orders": [200, "[]"],
                                      "http://127.0.0.1:8000/shop/missing": [404, "no"]})
    assert "PROBLEM: " in said and "The page at 'missing' answered with code 404." in said
    assert page["ended"] == 1


def test_a_page_sends_to_its_website(tmp_path):
    source = """create a window called shop
add a text box called guest
add a button called book showing "Book"
add a label called got
when book is clicked:
    booking is a booking with guest guest's text and nights 2
    answer is "none"
    try to send booking to the page at "/book" and call it answer; if that fails:
        show "not booked"
    set got's text to answer
    try to send "hello" to the page at "/note"; if that fails:
        show "no note"
"""
    page, said, _ = run_page(tmp_path, source, [["type", "input", 0, "Bea \"B\""], ["click", "button", 0]],
                             answers={"POST http://127.0.0.1:8000/book": [200, "Booked"],
                                      "POST http://127.0.0.1:8000/note": [500, "no"]})
    assert texts(page["body"])[-1] == "Booked"
    assert page["asked"] == [
        ["POST http://127.0.0.1:8000/book", "application/json; charset=utf-8",
         '{"guest": "Bea \\"B\\"", "nights": 2}'],
        ["POST http://127.0.0.1:8000/note", "text/plain; charset=utf-8", "hello"]]
    assert said == "SHOWN: no note\n"


def test_a_mistake_in_a_page_is_said_on_it(tmp_path):
    source = """create a window called shop
add a button called go
when go is clicked:
    n is 0
    show 10 divided by n
"""
    page, said, _ = run_page(tmp_path, source, [["click", "button", 0]])
    assert "PROBLEM: " in said and "I can't divide by zero" in said
    assert page["ended"] == 1


def test_the_build_holds_only_the_page_functions(tmp_path):
    _, _, made = run_page(tmp_path, BAKERY, files={"hills.svg": HILLS})
    from alankar.backend.web import imported_from_the_page
    imported = set(imported_from_the_page(made.wasm.read_bytes()))
    assert imported and imported <= set(page_functions())
    assert (made.folder / "alankar_page.js").exists()


def test_a_picture_not_named_as_text_is_warned_about(tmp_path):
    source = BAKERY + 'when order is clicked:\n    show 1\n'
    source = source.replace('add a picture called hills showing "hills.svg"',
                            'file is "hills.svg"\nadd a picture called hills showing file')
    program = tmp_path / "page.alk"
    with pytest.raises(AlankarError):  # (two sets of steps for one button: still refused)
        build_for_web(source, program)
    source = BAKERY.replace('add a picture called hills showing "hills.svg"',
                            'file is "hills.svg"\nadd a picture called hills showing file')
    program.write_text(source, encoding="utf-8")
    made = build_for_web(source, program, tmp_path / "out")
    assert any("named as text" in str(w) or "names as text" in str(w) for w in made.warnings)


def test_the_same_program_still_builds_for_windows(tmp_path):
    windowed = BAKERY.replace('add a picture called hills showing "hills.svg"', 'add a label called hills')
    made = build(windowed, tmp_path / "bakery.exe", path=tmp_path / "bakery.alk")
    assert made.exe.exists()
    with pytest.raises(AlankarError, match="A picture can only be shown in a page for now"):
        build(BAKERY, tmp_path / "pictured.exe", path=tmp_path / "pictured.alk")


def test_mistakes_with_the_new_controls_are_explained(tmp_path):
    from alankar.compiler import analyse
    def problem(source):
        found = analyse("create a window called shop\nadd a picture called hills showing \"h.png\"\n"
                        "add a label called note\n" + source).problems
        assert found
        return str(found[0])
    assert "'hills's offset' is a number of points" in problem('set hills\'s offset to "far"\n')
    assert "'note' is a label, so it can't be scrolled" in problem("when note is scrolled:\n    show 1\n")
    assert "A picture has no 'scroll'" in problem("show hills's scroll\n")

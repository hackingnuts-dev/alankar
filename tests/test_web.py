"""'alankar build for web': WebAssembly and a page that runs it. The page's own runner (alankar.js) is run here in
Node, with the answers typed in for it; so is Node's standard WASI, to show the program is ordinary WASI."""

import shutil
import subprocess
from pathlib import Path

import pytest

from alankar.backend.web import build_for_web
from alankar.errors import AlankarError
from alankar.tools import cli

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node runs the WebAssembly in these tests")

RUN_WITH_PAGE_RUNNER = r"""
const { run } = require(process.argv[2]);
const answers = JSON.parse(process.argv[4]);
run(require('fs').readFileSync(process.argv[3]), {
  write: (text, problem) => process.stdout.write(problem ? '!' + text : text),
  ask: (question) => { process.stdout.write('[' + question + ']'); return answers.shift(); },
}).then((code) => process.stdout.write('exit ' + code + '\n'));
"""

RUN_WITH_NODE_WASI = r"""
const { WASI } = require('node:wasi');
const wasi = new WASI({ version: 'preview1', returnOnExit: true });
WebAssembly.instantiate(require('fs').readFileSync(process.argv[2]), wasi.getImportObject())
  .then(({ instance }) => process.stdout.write('exit ' + wasi.start(instance) + '\n'));
"""

PROGRAM = """ask "What is your name?" and call it name
show "Hello, " joined with name
ask for age
show age plus 1
scores is a list of 70, 85.5, 90
show the average of scores
to double a number:
    give back number times 2
show double 21
show 2 to the power of 100
show "नमस्ते"
if building for web:
    show "in a browser"
otherwise:
    show 0
try to read the file notes.txt; if that fails:
    show "no files in a page"
show the number in "x"
"""


def _built(tmp_path, source):
    program = tmp_path / "hello.alk"
    program.write_text(source, encoding="utf-8")
    return build_for_web(source, program)


def _node(tmp_path, script, *arguments):
    runner = tmp_path / "runner.js"
    runner.write_text(script, encoding="utf-8")
    done = subprocess.run(["node", "--no-warnings", str(runner), *map(str, arguments)], capture_output=True,
                          timeout=60)
    return done.stdout.decode("utf-8")


def test_the_page_runs_the_program_asking_its_questions(tmp_path):
    made = _built(tmp_path, PROGRAM)
    assert made.folder == tmp_path / "hello_web" and made.wasm.stat().st_size < 200_000
    shown = _node(tmp_path, RUN_WITH_PAGE_RUNNER, made.folder / "alankar.js", made.wasm, '["Asha", "41"]')
    assert shown == ("What is your name? [What is your name?]Asha\nHello, Asha\nage? [age?]41\n42\n81.8333333333333\n"
                     "42\n1267650600228229401496703205376\nनमस्ते\nin a browser\nno files in a page\n"
                     "!Line 18: 'show the number in \"x\"'. \"x\" isn't a number.\nexit 1\n")


def test_the_page_holds_the_program_so_it_opens_from_the_folder(tmp_path):
    made = _built(tmp_path, 'show "hi"\n')
    page = made.page.read_text(encoding="utf-8")
    import base64
    assert base64.b64encode(made.wasm.read_bytes()).decode() in page
    assert "Alankar.run(program" in page and "function run(bytes, io)" in page


def test_the_program_is_ordinary_wasi(tmp_path):
    made = _built(tmp_path, 'show "in a browser"\nstop the program with code 4\n')
    assert _node(tmp_path, RUN_WITH_NODE_WASI, made.wasm).replace("\r\n", "\n") == "in a browser\nexit 4\n"


def test_a_page_reads_json(tmp_path):
    made = _built(tmp_path, 'data is the JSON in "[10, 20, [true, null]]"\n'
                            'show (item 1 of data as a whole number) plus (item 2 of data as a whole number)\n'
                            'show item 3 of data\nshow item 2 of (item 3 of data) is null\n'
                            'try to x is the JSON in "[1,"; if that fails:\n    show "not JSON"\n')
    assert _node(tmp_path, RUN_WITH_NODE_WASI, made.wasm).replace("\r\n", "\n") == (
        "30\n[true, null]\nyes\nnot JSON\nexit 0\n")


def test_what_a_page_cant_do_is_a_mistake(tmp_path):
    with pytest.raises(AlankarError, match=r"uses asking the AI, which a web page can't do"):
        _built(tmp_path, 'ask the AI "Hello"\n')
    _built(tmp_path, 'get the page at "https://example.com"\n')  # (a page gets pages with the browser's fetch)
    _built(tmp_path, 'if building for windows:\n    get the page at "https://example.com"\nshow 1\n')  # left out


def test_the_build_for_web_command(tmp_path, capsys):
    program = tmp_path / "hello.alk"
    program.write_text('show "hi"\n', encoding="utf-8")
    assert cli.main(["build", "for", "web", str(program)]) == 0
    assert "open index.html in a browser" in capsys.readouterr().out
    assert (tmp_path / "hello_web" / "hello.wasm").exists()
    assert "build for web" in cli.command_names()

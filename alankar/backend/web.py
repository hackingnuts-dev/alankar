"""'alankar build for web': a program as WebAssembly, and a page that runs it in any browser.

    alankar build for web hello.alk        makes the folder hello_web/ with
        hello.wasm      the program (WebAssembly, using the WASI C library)
        alankar.js      what lets a browser run it: what it shows appears on the page, and when it asks a
                        question, the browser asks it in a small box
        index.html      the page; it holds the program too, so it opens straight from the folder (no server)

The same LLVM IR as for Windows is made for the wasm32-wasi computer, and Zig's linker (pip package ziglang)
joins it with the WASI C library.
"""

from __future__ import annotations

import base64
import html
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..bridges.games.pillar import uses_games
from ..errors import AlankarError, BuildError

TRIPLE = "wasm32-unknown-wasi"

# The browser side of WASI: just what Alankar programs need. Anything else answers "not supported".
SHIM = r"""// Runs an Alankar program built for the web (WebAssembly with WASI) in a browser, or in Node.
// run(bytes, {write(text, isError), ask(question), args}) -> a promise of the program's exit code (args: the
// program's name and the words after it, for a cloud function; a page has none).
(function (root) {
  'use strict';
  const SUCCESS = 0, BADF = 8, NOSYS = 52;
  class Exit { constructor(code) { this.code = code; } }

  async function run(bytes, io) {
    const module = await WebAssembly.compile(bytes);
    let memory, line = '', typed = new Uint8Array(0), ended = false;
    const view = () => new DataView(memory.buffer);
    const decoder = new TextDecoder(), encoder = new TextEncoder();
    const wasi = {
      fd_write(fd, iovs, count, written) {
        let total = 0, text = '';
        for (let i = 0; i < count; i++) {
          const at = view().getUint32(iovs + i * 8, true), length = view().getUint32(iovs + i * 8 + 4, true);
          text += decoder.decode(new Uint8Array(memory.buffer, at, length), { stream: true });
          total += length;
        }
        if (fd === 1 || fd === 2) {
          io.write(text, fd === 2);
          line = (line + text).split('\n').pop();  // the question an 'ask' shows, before its answer
        } else return BADF;
        view().setUint32(written, total, true);
        return SUCCESS;
      },
      fd_read(fd, iovs, count, read) {
        if (fd !== 0) return BADF;
        if (typed.length === 0 && !ended) {
          const answer = io.ask(line.trim());
          if (answer === null || answer === undefined) ended = true;
          else { typed = encoder.encode(answer + '\n'); io.write(answer + '\n', false); line = ''; }
        }
        let total = 0;
        for (let i = 0; i < count && typed.length; i++) {
          const at = view().getUint32(iovs + i * 8, true), length = view().getUint32(iovs + i * 8 + 4, true);
          const part = typed.subarray(0, length);
          new Uint8Array(memory.buffer, at, part.length).set(part);
          typed = typed.subarray(part.length);
          total += part.length;
        }
        view().setUint32(read, total, true);
        return SUCCESS;
      },
      fd_fdstat_get(fd, stat) {
        if (fd > 2) return BADF;
        new Uint8Array(memory.buffer, stat, 24).fill(0);
        view().setUint8(stat, 2);  // a character device, like a terminal
        return SUCCESS;
      },
      fd_close: () => SUCCESS,
      fd_seek: () => NOSYS,
      fd_prestat_get: () => BADF,  // no folders: files can't be opened in a page
      args_sizes_get(count, size) {  // (a page has none; a cloud function is given its text: io.args)
        const all = (io.args || []).map((a) => encoder.encode(a + '\0'));
        view().setUint32(count, all.length, true);
        view().setUint32(size, all.reduce((n, a) => n + a.length, 0), true);
        return SUCCESS;
      },
      args_get(pointers, buffer) {
        let at = buffer;
        (io.args || []).forEach((a, i) => {
          const bytes = encoder.encode(a + '\0');
          new Uint8Array(memory.buffer, at, bytes.length).set(bytes);
          view().setUint32(pointers + i * 4, at, true);
          at += bytes.length;
        });
        return SUCCESS;
      },
      environ_sizes_get(count, size) { view().setUint32(count, 0, true); view().setUint32(size, 0, true); return SUCCESS; },
      environ_get: () => SUCCESS,
      clock_time_get(id, precision, time) {
        const now = id === 0 ? Date.now() * 1e6 : (typeof performance !== 'undefined' ? performance.now() : Date.now()) * 1e6;
        view().setBigUint64(time, BigInt(Math.round(now)), true);
        return SUCCESS;
      },
      random_get(at, length) {
        const bytes = new Uint8Array(memory.buffer, at, length);
        for (let i = 0; i < length; i += 65536) crypto.getRandomValues(bytes.subarray(i, i + 65536));
        return SUCCESS;
      },
      poll_oneoff(subscriptions, events, count, done) {  // waiting ('wait 1 second')
        let until = 0;
        for (let i = 0; i < count; i++) {
          const at = subscriptions + i * 48;
          if (view().getUint8(at + 8) === 0) until = Math.max(until, Number(view().getBigUint64(at + 24, true)) / 1e6);
        }
        const end = Date.now() + until;
        while (Date.now() < end) { /* a page can't sleep while a program runs */ }
        view().setUint32(done, 0, true);
        return SUCCESS;
      },
      sched_yield: () => SUCCESS,
      proc_exit(code) { throw new Exit(code); },
    };
    // A game (alankar_games.js) waits for each frame: the program is paused meanwhile (JSPI), so the page goes on.
    const wanted = WebAssembly.Module.imports(module);
    let game = null;
    if (wanted.some((w) => w.name === 'alkg_next_frame')) {
      if (!io.games || !io.games.bridge) throw new Error('This program is a game, and needs alankar_games.js.');
      if (typeof WebAssembly.Suspending !== 'function' || typeof WebAssembly.promising !== 'function')
        throw new Error('This game needs a browser that can pause a WebAssembly program while it waits for the next ' +
                        'frame (JSPI): a recent Chrome, Edge or Firefox.');
      game = io.games.bridge.games(() => memory, Object.assign({ write: io.write }, io.games));
    }
    // A program with a window is a page (alankar_page.js): it waits for each click, and for the pages it gets.
    let page = null;
    if (wanted.some((w) => w.name.startsWith('alkp_'))) {
      if (!io.page || !io.page.bridge) throw new Error('This program is a page, and needs alankar_page.js.');
      if (typeof WebAssembly.Suspending !== 'function' || typeof WebAssembly.promising !== 'function')
        throw new Error('This page needs a browser that can pause a WebAssembly program while it waits for a ' +
                        'click (JSPI): a recent Chrome, Edge or Firefox.');
      page = io.page.bridge.page(() => memory, Object.assign({ write: io.write }, io.page));
    }
    const imports = {};
    for (const w of wanted) {
      imports[w.module] = imports[w.module] || {};
      if (w.kind !== 'function') continue;
      if (game && w.module === 'env' && w.name === 'alkg_next_frame')
        imports.env[w.name] = new WebAssembly.Suspending(game.nextFrame);
      else if (game && w.module === 'env' && game.imports[w.name]) imports.env[w.name] = game.imports[w.name];
      else if (page && w.module === 'env' && page.suspending[w.name])
        imports.env[w.name] = new WebAssembly.Suspending(page.suspending[w.name]);
      else if (page && w.module === 'env' && page.imports[w.name]) imports.env[w.name] = page.imports[w.name];
      else imports[w.module][w.name] = (w.module === 'wasi_snapshot_preview1' && wasi[w.name]) || (() => NOSYS);
    }
    const instance = await WebAssembly.instantiate(module, imports);
    memory = instance.exports.memory;
    if (game) game.started(instance);
    if (page) page.started(instance);
    try {
      if (game || page) await WebAssembly.promising(instance.exports._start)();
      else instance.exports._start();
      return 0;
    } catch (e) {
      if (e instanceof Exit) return e.code;
      if (game && e instanceof io.games.bridge.Stopped) { io.write(e.message + '\n', true); return 1; }
      throw e;
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = { run };
  else root.Alankar = { run };
})(this);
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  body {{ font: 16px/1.5 system-ui, sans-serif; margin: 2rem auto; max-width: 48rem; padding: 0 1rem; color: #1b1b1b; }}
  h1 {{ font-size: 1.25rem; margin: 0 0 1rem; }}
  pre {{ background: #f6f6f4; border: 1px solid #ddd; border-radius: 6px; padding: 1rem; min-height: 6rem;
        white-space: pre-wrap; font: 15px/1.45 ui-monospace, Consolas, monospace; }}
  .problem {{ color: #b00020; }}
  button {{ font: inherit; padding: .4rem 1rem; }}
  @media (prefers-color-scheme: dark) {{ body {{ background: #121212; color: #eee; }}
    pre {{ background: #1e1e1e; border-color: #333; }} .problem {{ color: #ff7b7b; }} }}
</style>
</head>
<body>
<h1>{title}</h1>
<pre id="shown" aria-live="polite"></pre>
<button id="again">Run again</button>
<script>
{shim}
</script>
<script>
const program = Uint8Array.from(atob("{wasm}"), (c) => c.charCodeAt(0));
const shown = document.getElementById('shown');
function write(text, problem) {{
  const part = document.createElement('span');
  if (problem) part.className = 'problem';
  part.textContent = text;
  shown.appendChild(part);
}}
async function start() {{
  shown.textContent = '';
  try {{
    const code = await Alankar.run(program, {{ write, ask: (question) => prompt(question || 'Type an answer:') }});
    if (code !== 0) write('(The program stopped with code ' + code + '.)\\n', true);
  }} catch (problem) {{ write(String(problem) + '\\n', true); }}
}}
document.getElementById('again').addEventListener('click', start);
start();
</script>
</body>
</html>
"""


GAME_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  body {{ font: 16px/1.5 system-ui, sans-serif; margin: 0; background: #101014; color: #eee;
         display: flex; flex-direction: column; align-items: center; min-height: 100vh; justify-content: center; }}
  #game {{ position: relative; max-width: 100vw; }}
  canvas {{ display: block; max-width: 100vw; max-height: 85vh; background: #000; }}
  canvas.fits {{ width: 100vw; height: 85vh; object-fit: contain; }}
  canvas:fullscreen {{ max-width: none; max-height: none; width: 100vw; height: 100vh; object-fit: contain; }}
  #start {{ position: absolute; inset: 0; font: 600 1.5rem system-ui, sans-serif; color: #fff; cursor: pointer;
           background: rgba(0, 0, 0, .55); border: 0; }}
  pre {{ white-space: pre-wrap; font: 14px/1.4 ui-monospace, Consolas, monospace; max-width: 90vw; margin: .5rem; }}
  .problem {{ color: #ff7b7b; }}
</style>
</head>
<body>
<div id="game"><canvas id="screen" width="800" height="450"></canvas><button id="start">Click to play</button></div>
<pre id="shown" aria-live="polite"></pre>
<script>
{shim}
</script>
<script>
{games}
</script>
<script>
const program = Uint8Array.from(atob("{wasm}"), (c) => c.charCodeAt(0));
const files = {files};
const shown = document.getElementById('shown'), start = document.getElementById('start');
function write(text, problem) {{
  const part = document.createElement('span');
  if (problem) part.className = 'problem';
  part.textContent = text;
  shown.appendChild(part);
}}
async function play() {{
  start.hidden = true;
  shown.textContent = '';
  const AudioContext = window.AudioContext || window.webkitAudioContext;
  const audio = AudioContext ? new AudioContext() : null;
  try {{
    const ready = await AlankarGames.prepare(files, audio, write);
    const code = await Alankar.run(program, {{
      write, ask: (question) => prompt(question || 'Type an answer:'),
      games: {{ bridge: AlankarGames, canvas: document.getElementById('screen'), files: ready, audio,
               frame: () => new Promise((done) => requestAnimationFrame(done)) }},
    }});
    if (code !== 0) write('(The game stopped with code ' + code + '.)\\n', true);
  }} catch (problem) {{ write(String(problem.message || problem) + '\\n', true); }}
  if (audio) audio.close();
  start.textContent = 'Play again';
  start.hidden = false;
}}
start.addEventListener('click', play);
if (location.hash === '#play') play();  // (starts at once: sound may wait for a click or a key)
</script>
</body>
</html>
"""

APP_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font: 17px/1.6 system-ui, sans-serif; margin: 0; color: #1d1d1f; background: #fafaf8; }}
  .alankar-window {{ max-width: 48rem; margin: 0 auto; padding: 1.5rem 1rem 4rem; }}
  .alankar-menus {{ display: flex; gap: 1.25rem; padding: .5rem 0 1rem; border-bottom: 1px solid #ddd;
                   margin-bottom: 1rem; flex-wrap: wrap; }}
  .alankar-menus[hidden] {{ display: none; }}
  .alankar-menu {{ display: flex; gap: .25rem; align-items: center; }}
  .alankar-menu-name {{ font-weight: 600; margin-right: .25rem; }}
  .alankar-row {{ margin: .75rem 0; }}
  .alankar-row.alankar-buttons, .alankar-row.alankar-button-row {{ display: flex; gap: .5rem; flex-wrap: wrap; }}
  .alankar-picture {{ overflow: hidden; border-radius: 12px; }}
  .alankar-picture img {{ display: block; width: 100%; height: auto; will-change: transform; }}
  h2 {{ font-size: 2rem; line-height: 1.2; margin: 1.5rem 0 .5rem; }}
  p {{ margin: 0; }}
  button {{ font: inherit; padding: .5rem 1.1rem; border-radius: 8px; border: 1px solid #b9b9b9; background: #fff;
           color: inherit; cursor: pointer; }}
  button:hover {{ background: #f0f0ee; }}
  .alankar-menu-item {{ padding: .2rem .7rem; }}
  input, select {{ font: inherit; width: 100%; box-sizing: border-box; padding: .5rem .7rem; border-radius: 8px;
                  border: 1px solid #b9b9b9; background: #fff; color: inherit; }}
  .alankar-problem, .problem {{ color: #b00020; white-space: pre-wrap; max-width: 48rem; margin: 1rem auto;
                                padding: 0 1rem; font: 15px/1.45 ui-monospace, Consolas, monospace; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #121212; color: #eee; }}
    button, input, select {{ background: #1e1e1e; border-color: #444; }}
    button:hover {{ background: #2a2a2a; }}
    .alankar-menus {{ border-color: #333; }}
    .alankar-problem, .problem {{ color: #ff7b7b; }}
  }}
</style>
</head>
<body>
<script>
{shim}
</script>
<script>
{page}
</script>
<script>
const program = Uint8Array.from(atob("{wasm}"), (c) => c.charCodeAt(0));
const files = {files};
function write(text, problem) {{
  if (!problem) {{ console.log(text); return; }}  // (what the program shows goes to the browser's console)
  const box = document.createElement('div');
  box.className = 'problem';
  box.setAttribute('role', 'alert');
  box.textContent = text;
  document.body.appendChild(box);
}}
Alankar.run(program, {{
  write, ask: (question) => prompt(question || 'Type an answer:'),
  page: {{ bridge: AlankarPage, document, window, files, fetch: (address, options) => fetch(address, options), base: location.href,
          WebSocket }},
}}).then((code) => {{ if (code !== 0) write('(The page stopped with code ' + code + '.)', true); }},
         (problem) => write(String(problem.message || problem), true));
</script>
</body>
</html>
"""

# A game's files, as the page holds them.
FILE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp",
              ".gif": "image/gif", ".svg": "image/svg+xml", ".webp": "image/webp", ".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg"}


@dataclass
class WebBuild:
    folder: Path
    wasm: Path
    page: Path
    warnings: list = field(default_factory=list)


def zig() -> list[str]:
    try:
        import ziglang
    except ImportError:
        raise BuildError("Building for the web needs Zig's linker. Install it into this Python with: "
                         "python -m pip install \"ziglang==0.17.1\" (or pip install -e \".[web]\" in Alankar's "
                         "folder). 'alankar doctor' checks everything else Alankar needs.") from None
    # (Zig itself, beside the package's launcher: 'python -m ziglang' starts a second Python for every call)
    binary = Path(ziglang.__file__).parent / ("zig.exe" if sys.platform == "win32" else "zig")
    return [str(binary)] if binary.is_file() else [sys.executable, "-m", "ziglang"]


def build_for_web(source: str, path: Path, folder: Path | None = None) -> WebBuild:
    from ..backend.llvm_backend import build_module, compile_to_object
    from ..checker.reachable import unreachable_steps
    from ..compiler import check_source
    from ..translator import translate
    program = check_source(source, path)
    from ..bridges.cloud.pillar import uses_cloud
    if uses_cloud(program.sentences):
        from ..runtime.web import NotOnTheWeb
        raise NotOnTheWeb("This program uses the cloud (files in S3 and cloud functions), which a web page can't do.",
                          why="It signs in to AWS with the AWS CLI on this computer, which a browser can't reach.",
                          fix="Build it for Windows, or put those steps inside 'if building for windows:'.")
    module = build_module(translate(program, target="web"), triple=TRIPLE)
    object_code, _ = compile_to_object(module)
    folder = folder or path.with_name(path.stem + "_web")
    folder.mkdir(parents=True, exist_ok=True)
    wasm = folder / (path.stem + ".wasm")
    is_game = uses_games(program.sentences)
    is_page = any(name.startswith("alkp_") for name in module.globals)  # (a window, or getting a page)
    with tempfile.TemporaryDirectory(prefix="alankar-web-") as work:
        obj = Path(work) / (path.stem + ".o")
        obj.write_bytes(object_code)
        # (a game's functions come from the page, alankar_games.js: the linker makes them imports, and only they
        # may be missing: see imported_from_the_page)
        extra = (["-Wl,--import-symbols", "-Wl,--export=malloc", "-Wl,--export-table"] if is_game or is_page
                 else [])
        from ..bridges.json_reading import SOURCE as JSON_READING
        from ..bridges.json_reading.pillar import uses_json
        if uses_json(program.sentences):  # reading JSON: its C, built for the web too
            extra.append(str(JSON_READING))
        linked = subprocess.run([*zig(), "cc", "-target", "wasm32-wasi", "-O2", "-s", *extra, "-o", str(wasm),
                                 str(obj)], capture_output=True, text=True)
    if linked.returncode != 0:
        raise BuildError(f"Linking for the web failed:\n{linked.stdout}{linked.stderr}".rstrip())
    if is_game or is_page:
        unknown = sorted(set(imported_from_the_page(wasm.read_bytes())) - set(game_functions())
                         - set(page_functions()))
        if unknown:
            raise BuildError(f"Linking for the web failed: {', '.join(unknown)} can't be found.")
    (folder / "alankar.js").write_text(SHIM, encoding="utf-8", newline="\n")
    page = folder / "index.html"
    title = html.escape(path.stem.replace("_", " "))
    program_wasm = base64.b64encode(wasm.read_bytes()).decode("ascii")
    warnings = unreachable_steps(program.sentences)
    if is_game:
        games_js = GAMES_JS.read_text(encoding="utf-8")
        (folder / "alankar_games.js").write_text(games_js, encoding="utf-8", newline="\n")
        files, missed = game_files(program, path)
        warnings = [*warnings, *missed]
        page.write_text(GAME_PAGE.format(title=title, shim=SHIM, games=games_js, wasm=program_wasm,
                                         files=json.dumps(files)), encoding="utf-8", newline="\n")
    elif is_page:
        page_js = PAGE_JS.read_text(encoding="utf-8")
        (folder / "alankar_page.js").write_text(page_js, encoding="utf-8", newline="\n")
        files, missed = page_files(program, path)
        warnings = [*warnings, *missed]
        page.write_text(APP_PAGE.format(title=title, shim=SHIM, page=page_js, wasm=program_wasm,
                                        files=json.dumps(files)), encoding="utf-8", newline="\n")
    else:
        page.write_text(PAGE.format(title=title, shim=SHIM, wasm=program_wasm), encoding="utf-8", newline="\n")
    return WebBuild(folder, wasm, page, warnings)


GAMES_JS = Path(__file__).parent.parent / "bridges" / "games" / "games_web.js"
PAGE_JS = Path(__file__).parent.parent / "bridges" / "page" / "page_web.js"


def page_functions() -> list[str]:
    """Every function of the page (alankar_page.js) a program may call (alkp_...): its list FUNCTIONS."""
    import re
    listed = re.search(r"const FUNCTIONS = \[(.*?)\];", PAGE_JS.read_text(encoding="utf-8"), re.S).group(1)
    return re.findall(r"'(alkp_\w+)'", listed)


def game_functions() -> list[str]:
    """Every function of the games bridge a program may call (alkg_...)."""
    from ..bridges.games.pillar import OPERATIONS
    return sorted({f"alkg_{op.tool}" for op in OPERATIONS.values()} | {"alkg_begin", "alkg_next_frame", "alkg_finish"})


def imported_from_the_page(wasm: bytes) -> list[str]:
    """The functions a WebAssembly file imports from 'env' (read from its import section)."""
    def number(at: int) -> tuple[int, int]:  # (LEB128)
        value = shift = 0
        while True:
            byte = wasm[at]
            value |= (byte & 0x7F) << shift
            at += 1
            shift += 7
            if byte < 0x80:
                return value, at

    def name(at: int) -> tuple[str, int]:
        length, at = number(at)
        return wasm[at:at + length].decode("utf-8"), at + length

    def limits(at: int) -> int:
        flags, at = number(at)
        _, at = number(at)
        if flags & 1:
            _, at = number(at)
        return at
    at, found = 8, []
    while at < len(wasm):
        section, at = wasm[at], at + 1
        size, at = number(at)
        if section != 2:  # (2: the imports)
            at += size
            continue
        count, inside = number(at)
        for _ in range(count):
            module, inside = name(inside)
            field_name, inside = name(inside)
            kind, inside = wasm[inside], inside + 1
            if kind == 0:  # a function: its type's number
                _, inside = number(inside)
                if module == "env":
                    found.append(field_name)
            elif kind == 1:  # a table: what it holds, then its limits
                inside = limits(inside + 1)
            elif kind == 2:  # memory: its limits
                inside = limits(inside)
            else:  # a global: its type, and whether it changes
                inside += 2
        break
    return found


def game_files(program, path: Path) -> tuple[dict, list]:
    """The pictures and sounds a game names (as text written in it), read from next to it, for the page to hold;
    and a warning for each one named some other way, which the page can't know to hold."""
    from ..bridges.games.pillar import game_nodes
    from ..reader.tree import TextLiteral
    files, missed = {}, []
    for node in game_nodes(program.sentences):
        if getattr(node, "op", None) not in ("picture", "sprite picture", "sound", "music"):
            continue
        named = node.values[0]
        if not isinstance(named, TextLiteral):
            missed.append(AlankarError("The page holds only the files a game names as text, as in 'play the sound "
                                       "\"coin.wav\"', so this one won't be there in a browser.", at=node.line))
            continue
        found = path.parent / named.value
        kind = FILE_TYPES.get(found.suffix.lower())
        if kind and found.exists():
            files[named.value] = {"type": kind, "data": base64.b64encode(found.read_bytes()).decode("ascii")}
    return files, missed


def page_files(program, path: Path) -> tuple[dict, list]:
    """The pictures a page names (a picture's 'showing "hills.jpg"', or text it is set to), read from next to the
    program, for the page to hold; and a warning for each one named some other way."""
    from ..checker.checker import _every_node
    from ..reader.tree import AddControl, Set, TextLiteral
    pictures = {c.name for c in program.controls if c.what == "picture"}
    files, missed, named = {}, [], []
    for node in _every_node(program.sentences):
        if isinstance(node, AddControl) and node.what == "picture":
            named.append((node.text, node.line))
        elif isinstance(node, Set) and node.name in pictures and node.path == ["text"]:
            named.append((node.value, node.line))
    for value, line in named:
        if not isinstance(value, TextLiteral):
            missed.append(AlankarError("The page holds only the pictures it names as text, as in 'add a picture "
                                       "called hills showing \"hills.jpg\"', so this one is looked for next to the "
                                       "page instead.", at=line))
            continue
        found = path.parent / value.value
        kind = FILE_TYPES.get(found.suffix.lower())
        if kind and found.exists():
            files[value.value] = f"data:{kind};base64," + base64.b64encode(found.read_bytes()).decode("ascii")
    return files, missed


__all__ = ["build_for_web", "WebBuild", "AlankarError"]

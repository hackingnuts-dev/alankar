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
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import AlankarError, BuildError

TRIPLE = "wasm32-unknown-wasi"

# The browser side of WASI: just what Alankar programs need. Anything else answers "not supported".
SHIM = r"""// Runs an Alankar program built for the web (WebAssembly with WASI) in a browser, or in Node.
// run(bytes, {write(text, isError), ask(question)}) -> a promise of the program's exit code.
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
      args_sizes_get(count, size) { view().setUint32(count, 0, true); view().setUint32(size, 0, true); return SUCCESS; },
      args_get: () => SUCCESS,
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
    const imports = {};
    for (const wanted of WebAssembly.Module.imports(module)) {
      imports[wanted.module] = imports[wanted.module] || {};
      if (wanted.kind === 'function')
        imports[wanted.module][wanted.name] = (wanted.module === 'wasi_snapshot_preview1' && wasi[wanted.name]) || (() => NOSYS);
    }
    const instance = await WebAssembly.instantiate(module, imports);
    memory = instance.exports.memory;
    try { instance.exports._start(); return 0; }
    catch (e) { if (e instanceof Exit) return e.code; throw e; }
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


@dataclass
class WebBuild:
    folder: Path
    wasm: Path
    page: Path
    warnings: list = field(default_factory=list)


def zig() -> list[str]:
    try:
        import ziglang  # noqa: F401
    except ImportError:
        raise BuildError("Building for the web needs Zig's linker. Install it into this Python with: "
                         "python -m pip install \"ziglang==0.17.1\" (or pip install -e \".[web]\" in Alankar's "
                         "folder). 'alankar doctor' checks everything else Alankar needs.") from None
    return [sys.executable, "-m", "ziglang"]


def build_for_web(source: str, path: Path, folder: Path | None = None) -> WebBuild:
    from ..backend.llvm_backend import build_module, compile_to_object
    from ..checker.reachable import unreachable_steps
    from ..compiler import check_source
    from ..translator import translate
    program = check_source(source, path)
    module = build_module(translate(program, target="web"), triple=TRIPLE)
    object_code, _ = compile_to_object(module)
    folder = folder or path.with_name(path.stem + "_web")
    folder.mkdir(parents=True, exist_ok=True)
    wasm = folder / (path.stem + ".wasm")
    with tempfile.TemporaryDirectory(prefix="alankar-web-") as work:
        obj = Path(work) / (path.stem + ".o")
        obj.write_bytes(object_code)
        linked = subprocess.run([*zig(), "cc", "-target", "wasm32-wasi", "-O2", "-s", "-o", str(wasm), str(obj)],
                                capture_output=True, text=True)
    if linked.returncode != 0:
        raise BuildError(f"Linking for the web failed:\n{linked.stdout}{linked.stderr}".rstrip())
    (folder / "alankar.js").write_text(SHIM, encoding="utf-8", newline="\n")
    page = folder / "index.html"
    page.write_text(PAGE.format(title=html.escape(path.stem.replace("_", " ")), shim=SHIM,
                                wasm=base64.b64encode(wasm.read_bytes()).decode("ascii")),
                    encoding="utf-8", newline="\n")
    return WebBuild(folder, wasm, page, unreachable_steps(program.sentences))


__all__ = ["build_for_web", "WebBuild", "AlankarError"]

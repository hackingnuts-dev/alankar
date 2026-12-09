"""`alankar mcp`: Alankar as an MCP server, so AI assistants (Claude Code, Claude Desktop, Codex, VS Code) can
write, check, build, run, test and package Alankar programs on this computer.

It speaks MCP over stdio (the assistant starts it), through the official MCP Python SDK, and works in one folder:
--root (the current folder if not given). It never reads or writes outside it.

Running a program (the 'run' and 'test' tools) asks the person first, through the assistant (MCP elicitation),
and runs it in a sandbox (sandbox.py): its own folder, no network, no other files, and limits on time and memory.
An assistant that can't ask the person can run programs only if the person started the server with --allow-run,
and then only in the sandbox: a run with the network always asks. Nothing is ever installed or downloaded:
a program that needs a pillar says which 'alankar install' command the person can run.
"""

from __future__ import annotations

import threading
import zipfile
from pathlib import Path

from .. import __version__
from ..errors import AlankarError, BuildError

TARGETS = ("this computer", "windows", "linux", "web", "esp32", "uno", "pico", "arduino")
PHONES = ("phone", "phones", "android", "iphone", "ios", "mobile")
SKIPPED = {".git", ".alankar", "build", "dist", "node_modules", ".venv", "__pycache__"}

INSTRUCTIONS = """\
Alankar is a programming language written in plain English sentences; these tools write, check, build, run, test
and package Alankar programs (.alk files) in one folder on the person's computer.
- Start with 'rulebook' (the basics: how to work, the rules, the maths words, the topics). Ask it for a topic
  (a window, a website, a game, shapes...) before writing that kind of program. Use 'reference' to find the exact
  sentence for something. Use only sentences Alankar has: never guess syntax from other languages.
- 'write_program' saves a program and checks it; fix every mistake it reports before anything else, then 'check'
  again. Add 'test that ...' lines for taught sentences and run 'test'.
- 'run' and 'test' ask the person first and run the program in a sandbox (no network, only its own folder, time
  and memory limits). Give the answers to the program's questions as 'input', one per line.
- 'build' makes the program for this computer, Windows, Linux, the web or a board; 'package' makes a zip to share.
- If a build needs a pillar that isn't installed, tell the person the 'alankar install ...' command; never try to
  install anything. Be honest about what Alankar can't do yet.
"""


class Workspace:
    """The folder the server works in, and what it has been allowed to do."""

    def __init__(self, root: Path, allow_run: bool = False):
        self.root = root.resolve()
        self.allow_run = allow_run
        self.runs_allowed = False          # (the person said yes to sandboxed runs for the rest of the session)
        self.lock = threading.Lock()       # (one build at a time)

    def path(self, name: str, program: bool = True) -> Path:
        """A path inside the folder (never outside it); a program's must end in .alk."""
        if not name or not name.strip():
            raise AlankarError("Give the program's file name, such as 'hello.alk'.")
        path = (self.root / name.strip()).resolve()
        if not path.is_relative_to(self.root):
            raise AlankarError(f"'{name}' is outside the folder this server works in ({self.root}).",
                               fix="Use a path inside it, such as 'hello.alk' or 'games/snake.alk'.")
        if program and path.suffix.lower() != ".alk":
            raise AlankarError(f"'{name}' isn't an Alankar program: their names end in .alk.")
        return path

    def name(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def existing(self, name: str) -> Path:
        path = self.path(name)
        if not path.is_file():
            raise AlankarError(f"There is no program '{name}' in {self.root}.",
                               fix="'list_programs' lists them; 'write_program' makes one.")
        return path


# --- what the tools do (plain functions, so they can be tested without MCP) -----------------------------------

def programs_text(space: Workspace) -> str:
    found = []
    for path in sorted(space.root.rglob("*.alk")):
        if not any(part in SKIPPED or part.startswith(".") for part in path.relative_to(space.root).parts[:-1]):
            found.append(f"{space.name(path)} ({path.stat().st_size:,} bytes)")
    return ("Programs in " + str(space.root) + ":\n" + "\n".join(found)) if found else \
        f"There are no Alankar programs in {space.root} yet."


def check_text(source: str, path: Path) -> tuple[bool, str]:
    """(clean, what the compiler says) for a program's text."""
    from ..compiler import analyse
    analysis = analyse(source, path)
    lines = [str(problem) for problem in analysis.problems]
    lines += [f"{'Note' if getattr(w, 'note', False) else 'Warning'}: {w}" for w in analysis.warnings]
    if not analysis.problems:
        return True, "No mistakes found." + ("\n" + "\n".join(lines) if lines else "")
    return False, f"{len(analysis.problems)} mistake{'s' if len(analysis.problems) != 1 else ''}:\n" + \
        "\n\n".join(lines)


def check_program(space: Workspace, name: str) -> str:
    from ..compiler import read_source
    path = space.existing(name)
    return f"{space.name(path)}: " + check_text(read_source(path), path)[1]


def save_program(space: Workspace, name: str, text: str) -> str:
    path = space.path(name)
    existed = path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = text.replace("\r\n", "\n")
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    clean, said = check_text(path.read_text(encoding="utf-8"), path)
    return (f"{'Replaced' if existed else 'Saved'} {space.name(path)}. Checked: {said}"
            + ("" if clean else "\nFix these, then save it again."))


def program_text(space: Workspace, name: str) -> str:
    path = space.existing(name)
    return path.read_text(encoding="utf-8")


def _pillar_text(problem: BuildError) -> str:
    pillar = getattr(problem, "pillar", None)
    if pillar:
        return (f"Not built: {problem}\nIt needs the {pillar} pillar, which isn't installed. Ask the person to run "
                f"'alankar install {pillar}' in a terminal (it says the download's size and licence, and asks "
                f"them first); don't install it yourself.")
    return f"Build problem: {problem}"


def _target(target: str) -> str:
    from ..compiler import this_system
    wanted = (target or "this computer").strip().lower().removeprefix("for ").strip()
    if wanted in PHONES:
        raise AlankarError("Alankar can't build apps for phones yet: that is Alankar Mobile, step 16 of the "
                           "roadmap.", fix="'web' makes a page that works in a phone's browser today.")
    if wanted not in TARGETS:
        raise AlankarError(f"Alankar can't build for '{target}'.", fix="Choose one of: " + ", ".join(TARGETS) + ".")
    return this_system() if wanted == "this computer" else wanted


def build_program(space: Workspace, name: str, target: str = "this computer") -> tuple[Path, str]:
    """Build into build/<target>/ in the folder: (what was made, what to say)."""
    from ..compiler import build, read_source, this_system
    path = space.existing(name)
    system = _target(target)
    source = read_source(path)
    out = space.root / "build" / system
    out.mkdir(parents=True, exist_ok=True)
    with space.lock:
        if system == "web":
            from ..backend.web import build_for_web
            made = build_for_web(source, path, out / f"{path.stem}_web")
            return made.folder, f"Built {space.name(made.folder)}: open {made.page.name} in a browser to run it."
        if system in ("windows", "linux"):
            if system == "windows" and this_system() != "windows":
                raise AlankarError("Programs for Windows can only be built on Windows, for now.")
            exe = out / (path.stem + (".exe" if system == "windows" else ""))
            result = build(source, exe, path=path, target=system)
            warnings = "".join(f"\nWarning: {w}" for w in result.warnings)
            size = result.exe.stat().st_size
            note = (" It runs on Linux (x86-64), with nothing installed." if system == "linux" and
                    this_system() != "linux" else "")
            return result.exe, f"Built {space.name(result.exe)} ({size:,} bytes).{note}{warnings}"
        from ..backend.arduino import DEFAULT_BOARD, build_for_arduino
        from ..backend.wokwi import write_project
        board = DEFAULT_BOARD if system == "arduino" else system
        made = build_for_arduino(source, path, out / path.stem, board, None)
        folder = write_project(made, path)
        size = (f" It uses {made.program_bytes:,} of the board's {made.board.flash:,} bytes of program memory."
                if made.program_bytes else "")
        return folder, (f"Built {folder} for the {made.board.name}.{size} The person can put it on the board with "
                        f"'alankar build for {board} {space.name(path)} --port PORT', or watch it on a simulated "
                        f"board with 'alankar simulate {space.name(path)} --board {board}'.")


def build_text(space: Workspace, name: str, target: str = "this computer") -> str:
    try:
        return build_program(space, name, target)[1]
    except BuildError as problem:
        return _pillar_text(problem)


def package_program(space: Workspace, name: str, target: str = "this computer") -> str:
    """Build, then put what was made (with the libraries beside it) in dist/<program>-<target>.zip."""
    try:
        made, said = build_program(space, name, target)
    except BuildError as problem:
        return _pillar_text(problem)
    system = _target(target)
    stem = space.existing(name).stem
    dist = space.root / "dist"
    dist.mkdir(exist_ok=True)
    archive = dist / f"{stem}-{system}.zip"
    if made.is_dir():
        files = [p for p in sorted(made.rglob("*")) if p.is_file()]
        base = made.parent
    else:
        files = [p for p in sorted(made.parent.iterdir()) if p.is_file() and
                 (p == made or p.suffix.lower() in (".dll", ".so") or ".so." in p.name)]
        base = made.parent
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for file in files:
            z.write(file, f"{stem}/{file.relative_to(base).as_posix()}")
        z.writestr(f"{stem}/README.txt", _readme(stem, system))
    count = "the program" if len(files) == 1 else f"{len(files)} files"
    return f"{said}\nPackaged {space.name(archive)} ({archive.stat().st_size:,} bytes: {count} and a README)."


def _readme(stem: str, system: str) -> str:
    how = {"windows": f"Double-click {stem}.exe, or run it in a terminal. Nothing needs to be installed.",
           "linux": f"In a terminal: chmod +x {stem} && ./{stem}. Nothing needs to be installed (x86-64 Linux).",
           "web": "Open the .html page in a browser (or put the folder on any web server)."}
    return (f"{stem}, made with Alankar {__version__}.\n\n"
            + how.get(system, "Put it on the board with 'alankar build for ... --port PORT', or open the folder "
                              "in VS Code and run 'Wokwi: Start Simulator'.") + "\n")


def run_built(space: Workspace, name: str, input_text: str, words: list[str], seconds: float, network: bool,
              testing: bool = False) -> str:
    """Build into a work folder, then run in the sandbox, in .alankar/runs/<program>."""
    from ..compiler import analyse, build, read_source
    from ..reader.tree import TestThat
    from ..workfolders import work_folder
    from . import sandbox
    from .cli import _every_sentence, program_file
    path = space.existing(name)
    source = read_source(path)
    if testing and not any(isinstance(s, TestThat) for s in _every_sentence(analyse(source, path).program.sentences)):
        return f"{space.name(path)} has no 'test that' sentences yet. Add one, for example: test that double 21 is 42"
    seconds = min(max(float(seconds), 1.0), 300.0)
    try:
        with space.lock, work_folder("alankar-mcp-") as work:
            result = build(source, work / program_file(path).name, testing=testing, path=path)
            ran = sandbox.run(result.exe, space.root / ".alankar" / "runs" / path.stem, words=words,
                              input_text=input_text, seconds=seconds, network=network, data_from=path.parent)
    except BuildError as problem:
        return _pillar_text(problem)
    except sandbox.SandboxUnavailable as problem:
        return str(problem)
    if ran.timed_out:
        ended = f"It was stopped after {seconds:g} seconds (the time limit; 'seconds' can give it up to 300)."
    else:
        ended = f"It ended with exit code {ran.code} after {ran.seconds:.2f} seconds."
    parts = [f"Ran {space.name(path)} {ran.isolation}. {ended}", "Output:", ran.output.rstrip() or "(none)"]
    if ran.errors.strip():
        parts += ["Errors:", ran.errors.rstrip()]
    if ran.made:
        parts.append(f"Files it made or changed, in {space.name(ran.folder)}: " + ", ".join(ran.made))
    return "\n".join(parts)


# --- the MCP server -----------------------------------------------------------------------------------------

def make_server(space: Workspace):
    """The MCP server, with its tools (mcp_app.py, which needs the MCP Python SDK)."""
    from .mcp_app import make_server as make
    return make(space)


def main(root: Path | None = None, allow_run: bool = False) -> int:
    import sys
    try:
        import mcp  # noqa: F401
    except ImportError:
        print("'alankar mcp' needs the MCP Python SDK, which comes with Alankar's release. In a source checkout: "
              "pip install mcp", file=sys.stderr)
        return 2
    space = Workspace(root or Path.cwd(), allow_run)
    if not space.root.is_dir():
        print(f"There is no folder {space.root}.", file=sys.stderr)
        return 1
    make_server(space).run("stdio")
    return 0

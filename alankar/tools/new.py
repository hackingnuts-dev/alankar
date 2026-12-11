"""`alankar new NAME`: a new project, with everything an AI assistant needs to write correct Alankar.

    NAME/
        NAME.alk            a first program (with a test), to change
        README.md           how to check, run, test and build it
        ALANKAR-RULES.md    the rulebook ('alankar rulebook'), for assistants that read files
        AGENTS.md           what assistants should know (Codex, VS Code and others read it)
        CLAUDE.md           the same, for Claude Code (it includes AGENTS.md)
        .mcp.json           connects Claude Code to 'alankar mcp' in this folder
        .vscode/mcp.json    the same for VS Code
        .codex/config.toml  the same for Codex
        .gitignore          what is built, packaged or run
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .. import __version__


def server_command() -> tuple[str, list[str]]:
    """How an assistant starts this Alankar's MCP server: the installed launcher (which follows 'alankar
    upgrade'), or, for Alankar's source, its Python. Windows' .cmd launcher goes through cmd /c, since assistants
    built on Node can't start a .cmd file directly."""
    from .upgrade import install_root
    root = install_root()
    if root is not None:
        if sys.platform == "win32":
            return "cmd", ["/c", str(root / "alankar.cmd"), "mcp"]
        return str(root / "bin" / "alankar"), ["mcp"]
    return sys.executable, ["-m", "alankar", "mcp"]


def client_settings(root: str | None = None) -> dict[str, str]:
    """Each assistant's settings for this server, as text, by file name. root: the folder it works in (left out:
    the folder the assistant starts it in, the project's own)."""
    command, args = server_command()
    args = args + (["--root", root] if root else [])
    toml_args = ", ".join(json.dumps(a) for a in args)
    return {
        ".mcp.json": json.dumps({"mcpServers": {"alankar": {"command": command, "args": args}}}, indent=2) + "\n",
        ".vscode/mcp.json": json.dumps({"servers": {"alankar": {"type": "stdio", "command": command,
                                                                 "args": args}}}, indent=2) + "\n",
        ".codex/config.toml": f"[mcp_servers.alankar]\ncommand = {json.dumps(command)}\nargs = [{toml_args}]\n",
    }


def _first_program(title: str) -> str:
    return f"""note: {title}: a first program. Change it, then 'alankar check' it.
to greet a person:
    give back "Hello, " joined with person joined with "!"
test that greet "Asha" is "Hello, Asha!"
ask "What is your name?" and call it name
show greet name
"""


AGENTS = """\
# Working on {title}

This project is written in **Alankar**, a programming language made of plain English sentences (files end in
`.alk`). Alankar {version} made it.

- **Read `ALANKAR-RULES.md` before writing any Alankar.** Use only the sentences it lists: Alankar is not Python
  or any other language, and guessed syntax won't work.
- If the `alankar` MCP server is connected, use its tools: `rulebook` (the basics, and each topic's rules),
  `reference` (find a sentence), `write_program` (save and check), `check`, `build`, `run` and `test` (they ask
  the person, and run the program in a sandbox), and `package`.
- Otherwise use the commands: `alankar check FILE`, `alankar test FILE`, `alankar run FILE`, `alankar build FILE`
  (also `build for linux`, `for web`, `for esp32`).
- After every change, check the program and fix every mistake the compiler reports before anything else.
- If a build says a pillar isn't installed, tell the person the `alankar install ...` command it names. Never
  install anything yourself.
"""

README = """\
# {title}

Written in [Alankar](https://github.com/hackingnuts-dev/alankar).

- Check it: `alankar check {program}`
- Run it: `alankar run {program}`
- Test it: `alankar test {program}`
- Build it: `alankar build {program}` (or `alankar build for web {program}`)

AI assistants: Claude Code, VS Code and Codex find the `alankar mcp` server in this folder's settings
(`.mcp.json`, `.vscode/mcp.json`, `.codex/config.toml`); `AGENTS.md` and `ALANKAR-RULES.md` tell them how to
write Alankar.
"""

GITIGNORE = "build/\ndist/\n.alankar/\n*.exe\n"


def file_stem(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_").lower()
    return stem if stem and stem[0].isalpha() else f"program_{stem}" if stem else "program"


def make(folder: Path, force: bool = False, say=print) -> int:
    from ..ai.rulebook import rulebook
    if folder.exists() and any(folder.iterdir()) and not force:
        say(f"'{folder}' already has files in it. Choose a new folder, or add --force to add the project's files "
            f"(any of them already there are left as they are).")
        return 1
    title = folder.name
    program = f"{file_stem(title)}.alk"
    files = {program: _first_program(title),
             "README.md": README.format(title=title, program=program),
             "ALANKAR-RULES.md": rulebook(),
             "AGENTS.md": AGENTS.format(title=title, version=__version__),
             "CLAUDE.md": "@AGENTS.md\n",
             ".gitignore": GITIGNORE,
             **client_settings()}
    made = []
    for name, text in files.items():
        path = folder / name
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        made.append(name)
    say(f"Made {folder}: {', '.join(made)}.")
    say(f"Next: cd {folder}, then 'alankar run {program}'. To write it with an AI assistant, open the folder in "
        f"Claude Code, VS Code or Codex: they find Alankar's MCP server there (and ask you before using it).")
    return 0

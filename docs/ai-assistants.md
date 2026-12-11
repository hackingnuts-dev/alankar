# Alankar with AI assistants

AI assistants such as Claude Code, Claude Desktop, Codex and VS Code can write, check, build, run, test and package
Alankar programs on your computer through `alankar mcp`. It's an MCP server (MCP is the Model Context Protocol, the
standard way assistants use tools). It comes with Alankar, so there is nothing to install.

## Start a project

```
alankar new my-app
```

This makes `my-app/` with:
- a first program;
- `ALANKAR-RULES.md`, the rulebook (`alankar rulebook`), so assistants write Alankar that is correct;
- `AGENTS.md` and `CLAUDE.md`, which tell assistants how to work;
- the settings that connect Claude Code (`.mcp.json`), VS Code (`.vscode/mcp.json`) and Codex
  (`.codex/config.toml`) to Alankar.

Open the folder in one of them and ask for what you want ("make this a tip splitter for a restaurant bill"). The
assistant asks you once whether to use the project's Alankar server.

`alankar mcp --settings` shows the exact settings for this computer. Add `--root FOLDER` to choose the folder the
server works in.

## Claude Code

- **In a project made by `alankar new`:** open the folder (`cd my-app`, then `claude`). Claude Code finds
  `.mcp.json` and asks you to approve the `alankar` server.
- **For every project (user scope):** run this in a terminal once.
  - Windows: `claude mcp add --scope user --transport stdio alankar -- cmd /c "%LOCALAPPDATA%\Programs\Alankar\alankar.cmd" mcp`
  - Linux: `claude mcp add --scope user --transport stdio alankar -- ~/alankar/bin/alankar mcp` (use the folder you
    unpacked Alankar into)

  The server then works in the folder you start Claude Code in.
- **Check it:** `claude mcp list` lists `alankar`. Inside Claude Code, `/mcp` shows its tools.

When Claude wants to run a program, Claude Code shows you the question ("Run tip_splitter.alk in a sandbox ...?"),
and you answer yes or no.

## Claude Desktop

Claude Desktop isn't tied to a folder, so give the server one with `--root`. Open the settings file (in Claude
Desktop: Settings, Developer, Edit Config, which opens the right file wherever it is):
- Windows, Claude Desktop from the Microsoft Store:
  `%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json` (the Store
  keeps each app's settings in its own package folder)
- Windows, Claude Desktop from claude.ai's installer: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json` (Alankar doesn't run on macOS yet)

Add Alankar under `mcpServers`, with your own user name and folder (keep any servers already there, with a comma
between them):

```json
{
  "mcpServers": {
    "alankar": {
      "command": "cmd",
      "args": ["/c", "C:\\Users\\YOU\\AppData\\Local\\Programs\\Alankar\\alankar.cmd", "mcp",
               "--root", "C:\\Users\\YOU\\Documents\\Alankar projects"]
    }
  }
}
```

Then quit Claude Desktop completely (from the tray icon too) and start it again.

If Claude Desktop can't ask you questions for a server (MCP elicitation), Alankar won't run programs from it, and
says so. To allow runs in the sandbox anyway, add `"--allow-run"` to `args`. A run that needs the network still
needs a yes that Claude Desktop can't give, so do those in a terminal.

## VS Code and Codex

`alankar new` writes `.vscode/mcp.json` (VS Code with GitHub Copilot's agent mode) and `.codex/config.toml`
(Codex, for a project you trust). For another project, copy them from `alankar mcp --settings`.

## The tools

| Tool | What it does |
|---|---|
| `rulebook` | The basics of writing Alankar, or one topic's rules ("A website", "Shapes", "A game", ...) |
| `reference` | Finds the sentences and maths for something ("read a file", "button") |
| `list_programs`, `read_program` | The `.alk` files in the folder, and their text |
| `write_program` | Saves a program and checks it: the compiler's own words for each mistake |
| `check` | Checks a program without building it |
| `build` | For this computer, Windows, Linux, the web (a page), or a board (esp32, uno, pico) |
| `test` | Runs the `test that` sentences, after asking you, in the sandbox |
| `run` | Runs the program, after asking you, in the sandbox, with its answers given as input |
| `package` | Builds and zips it with a README, in `dist/`. Phones aren't a target yet; `web` works in a phone's browser |

## What it may do

- **Only one folder:** it reads and writes only inside its folder (`--root`, or the folder it starts in).
- **Nothing runs without your yes:** `run` and `test` ask you first. "Don't ask again" lasts until the assistant
  closes, and covers only runs in the sandbox.
- **Runs in a sandbox:** the program runs in a folder of its own (`.alankar/runs/NAME`), with a copy of the data
  files beside it.
  - On Windows, it is a Windows AppContainer: no network, and no files outside its folder.
  - On Linux, it is Landlock (Linux 5.13 or newer): it can't read your home folder or write outside its folder.
    It also gets no TCP connections, on Linux 6.7 or newer.
  - Everywhere: limits on time (30 seconds unless the assistant asks for up to 300), memory (2 GB) and processes,
    and its output is cut at 200,000 characters.
  - A program that needs the network (a website) can run outside the sandbox, but only after a yes that says so.
- **Never installs anything:** if a program needs a pillar, the assistant tells you the `alankar install ...`
  command, which says the size and licence and asks you.
- **Tested on 2026-12-09:**
  - Claude Code 2.1.340 (headless) connected, read the rulebook, wrote a tip splitter that checked clean the first
    time, and packaged it.
  - In headless mode nobody is there to answer the question, so its runs were declined, as they should be. The
    same server then ran the app's tests and two runs when the question was answered yes.
  - From the rebuilt Windows release (2026-12-09), Claude Code 2.1.341 (headless, with only the Alankar tools and a
    config of its own, `--mcp-config ... --strict-mcp-config`) read the rulebook, wrote a greeting program that
    checked clean, and built it; the program ran and said "Hello, Asha!".
  - On 2026-12-11, Claude Desktop (the Microsoft Store version, on Windows 11), with the installed Alankar 0.1.1
    as its `alankar` server and no `--allow-run`, wrote a program that adds the numbers 1 to 10 and ran it; it
    asked before the run.
  - VS Code and Codex: NOT RUN yet.
  - A program with a window, run in the sandbox: NOT RUN yet.

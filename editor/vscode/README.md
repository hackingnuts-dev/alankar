# Alankar for VS Code

Write programs in plain English. This extension gives `.alk` files:

- **Colouring**: sentence words, names, text, numbers and `note:` lines.
- **Autocomplete**: every sentence and synonym the language knows (`show`, `print`, `set … to …`, …), plus the names you have already given a value above the cursor.
- **Live mistakes**: the compiler's own plain-English messages, underlined as you type.
- **Quick fixes**: click the lightbulb (or press `Ctrl+.`) for "Did you mean 'total'?", "Add the closing quote", "Put … in double quotes", and more.
- **Hover help**: rest the mouse on a sentence word to see what it means, with an example; on a name to see what it holds.
- **Run button**: ▶ in the editor's title bar, or `Ctrl+F5`, builds the program into a real Windows program and runs it.
- **Formatting**: *Format Document* (`Shift+Alt+F`) lays the program out the standard way, exactly as `alankar tidy` does; it only ever changes spacing.
- **Debugger**: click left of a line number to set a breakpoint, then press `F5` (or the Debug button next to Run). The program pauses at breakpoints and at `pause here` lines: the *Variables* panel shows the value of every name, hovering over a name shows its value, and *Step Over* (`F10`) goes on one line at a time. When the program asks a question, type the answer in the *Debug Console*.
- **Documentation**: *Alankar: Write Documentation* makes a page from the program's `note:` lines (`alankar docs`) and opens it.
- **Interactive**: *Alankar: Open Interactive Alankar* opens a terminal where you type one sentence at a time and see what it does (`alankar interactive`).
- **Write with AI**: ✨ in the editor's title bar (or right-click a folder → *Write Program with AI*). Describe a program in English; the AI writes it, the Alankar compiler checks it, the AI fixes any mistakes, and the program opens, saved. Needs an [OpenRouter](https://openrouter.ai) key in the `OPENROUTER_API_KEY` environment variable (restart VS Code after setting it). The model can be changed with **Alankar: AI Model** (`alankar.aiModel`).

## Requirements

The extension talks to the Alankar language server, which is part of Alankar. **Install Alankar** (the Windows
installer, or the package for Linux): it brings its own Python and everything it builds with, and the extension
finds it by itself, through `alankar` on the PATH (on Windows, also in `%LOCALAPPDATA%\Programs\Alankar`). Nothing
else is needed. `alankar doctor` checks everything, and gives the command that fixes whatever is missing.

**Working on Alankar's source** instead: install it with the language-server extra into a `.venv`, which the
extension prefers when it sits in the workspace or in any folder above the open `.alk` file:

```
cd path\to\alankar
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[langserver]"
```

To use another Python, set **Alankar: Python Path** (`alankar.pythonPath`). The order is: that setting, a `.venv`,
the installed Alankar, then `python` on the PATH. An installed Alankar's Python is started with `-I`, as its own
launcher starts it, so no `PYTHON*` setting or user package can change it.

When a program needs a pillar that isn't installed (OpenCASCADE, raylib, ...), Alankar says the command that
installs it (`alankar install design`, for example), and in a terminal offers to run it, saying the size and
licence first.

## Commands

| Command | What it does |
| --- | --- |
| Alankar: Run Alankar Program (`Ctrl+F5`) | Saves and runs the current file |
| Alankar: Run Tests (`Ctrl+Shift+F5`) | Runs the program's `test that` sentences and shows which pass |
| Alankar: Debug Alankar Program (`F5`) | Runs the current file in the debugger |
| Alankar: Write Documentation | Writes the program's documentation from its notes and opens it |
| Alankar: Open Interactive Alankar | Type one sentence at a time and see the result |
| Alankar: Write Program with AI | Describe a program in English; the AI writes, checks and saves it |
| Alankar: Restart Language Server | Restarts the server, for example after reinstalling the compiler |

## Using the same language server in other editors

The server is a standard Language Server Protocol server. Any LSP-capable editor can start it with:

```
python -m alankar.langserver
```

It speaks over standard input and output and serves files with the `alankar` language id (`.alk`).

The debugger is a standard Debug Adapter Protocol adapter, started with:

```
python -m alankar.debugger
```

## For language authors

Completion, hover and colouring all come from `alankar/patterns/*.patterns`. After changing the table, regenerate the colouring grammar:

```
python -m alankar.tools.grammar editor/vscode/syntaxes/alankar.tmLanguage.json
```

The test suite fails if you forget.

## Watch a program on a simulated board

Programs for an Arduino Uno, an ESP32 or a Raspberry Pi Pico can be watched running with no board at all:

1. Install the **Wokwi Simulator** extension (free for personal use), and run **Wokwi: Request a New License** once.
2. Open a board program, such as `examples/thermometer.alk`, and click the circuit-board button (or run
   **Alankar: Watch on a Simulated Board**), then choose the board.
3. Alankar builds it (it needs `arduino-cli` with that board's tools) and starts the simulator: the board, its
   lights and sensors, and what it sends over serial. Click a temperature sensor while it runs to change the
   temperature.

Simulation time counts against the Wokwi plan's minutes; stop the simulator when you've seen enough. From a
terminal, `alankar simulate thermometer.alk --board esp32 --seconds 5` runs it for at most 5 seconds and says how
many minutes it used.

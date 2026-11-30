# Alankar for VS Code

Write programs in plain English. This extension gives `.alk` files:

- **Colouring**: sentence words, names, text, numbers and `note:` lines.
- **Autocomplete**: every sentence and synonym the language knows (`show`, `print`, `set … to …`, …), plus the names you have already given a value above the cursor.
- **Live mistakes**: the compiler's own plain-English messages, underlined as you type.
- **Quick fixes**: click the lightbulb (or press `Ctrl+.`) for "Did you mean 'total'?", "Add the closing quote", "Put … in double quotes", and more.
- **Hover help**: rest the mouse on a sentence word to see what it means, with an example; on a name to see what it holds.
- **Run button**: ▶ in the editor's title bar, or `Ctrl+F5`, builds the program into a real Windows program and runs it.
- **Write with AI**: ✨ in the editor's title bar (or right-click a folder → *Write Program with AI*). Describe a program in English; the AI writes it, the Alankar compiler checks it, the AI fixes any mistakes, and the program opens, saved. Needs an [OpenRouter](https://openrouter.ai) key in the `OPENROUTER_API_KEY` environment variable (restart VS Code after setting it). The model can be changed with **Alankar: AI Model** (`alankar.aiModel`).

## Requirements

The extension talks to the Alankar language server, which is part of the Alankar compiler (Python).
Install the compiler with the language-server extra into a Python 3.11+ environment:

```
cd path\to\alankar
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[langserver]"
```

Building programs also needs *Visual Studio Build Tools* with "Desktop development with C++" (for the linker).

The extension finds Python automatically when a `.venv` sits in the workspace or in any folder above the open `.alk` file.
Otherwise set **Alankar: Python Path** (`alankar.pythonPath`) to the Python that has Alankar installed.

## Commands

| Command | What it does |
| --- | --- |
| Alankar: Run Alankar Program (`Ctrl+F5`) | Saves and runs the current file |
| Alankar: Run Tests (`Ctrl+Shift+F5`) | Runs the program's `test that` sentences and shows which pass |
| Alankar: Write Program with AI | Describe a program in English; the AI writes, checks and saves it |
| Alankar: Restart Language Server | Restarts the server, for example after reinstalling the compiler |

## Using the same language server in other editors

The server is a standard Language Server Protocol server. Any LSP-capable editor can start it with:

```
python -m alankar.langserver
```

It speaks over standard input and output and serves files with the `alankar` language id (`.alk`).

## For language authors

Completion, hover and colouring all come from `alankar/patterns/*.patterns`. After changing the table, regenerate the colouring grammar:

```
python -m alankar.tools.grammar editor/vscode/syntaxes/alankar.tmLanguage.json
```

The test suite fails if you forget.

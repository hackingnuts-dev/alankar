# Alankar Studio: the plan

Alankar Studio is a small built-in editor, so beginners never need a terminal. You write a program, press Run (F5),
and see what it shows. A mistake is shown with its line, in red. It is part of 0.1.1, Windows first. This page says
what was chosen and why, and how Linux comes next.

## What it does (both systems)

- A window with the Alankar logo, a code area with line numbers, and colours for Alankar's words:

  | Colour | What |
  |---|---|
  | Bold blue | A sentence's first word |
  | Violet | Maths words |
  | Green | Text in quotes |
  | Orange | Numbers |
  | Grey italic | `note:` lines |

  The words come from the pattern table at build time (`alankar/tools/studio.py`), so Studio colours exactly the
  words the compiler knows.
- A big Run button and F5. While a program runs, the button becomes Stop (Shift+F5), which ends the program and
  everything it started.
- An output panel below it. "Line N:" lines are in red, and double-clicking one goes to that line. The line-number
  gutter marks the first mistake. An Answer box sends typed answers to a program that asks.
- File: New, Open, Save, Save As (`.alk`). Examples: the five demos, copied to Documents/Alankar/Examples first,
  so the installed ones stay as they are.
- A program is run with the Alankar it was installed with: `python -X utf8 -m alankar run FILE`, with the program's
  folder as the working folder. Nothing is downloaded.

## Windows (done, in 0.1.1)

`studio/windows/studio.c` is about 1,200 lines of C. It uses only Windows' own parts: user32, gdi32, comctl32,
comdlg32, shell32, and the RichEdit control in msftedit.dll. It is compiled by the Zig that comes with Alankar
(`zig cc -target x86_64-windows-gnu`) when a release is built. That gives `alankar-studio.exe`, about 0.5 MB, which
opens its window in about 0.1 s and uses about 21 MB (about 3 MB of it its own private memory). It has no GPL code
and needs nothing installed.

The installer adds:
- a Start-menu shortcut "Alankar Studio", with alankar.ico;
- a desktop shortcut, if its box is ticked (it starts unticked);
- the `.alk` file type under HKCU\Software\Classes, so double-clicking a program opens it in Studio. It is for this
  person alone and removed on uninstall.

The copy at the top of the install folder starts the Studio in `versions\<current>\`, so `alankar upgrade`
upgrades Studio too.

### Why C, and not Alankar or Tkinter

- **Alankar itself** (the desktop-app pillar) was the first choice. Its windows have buttons, one-line text boxes,
  labels, lists and menus. They don't yet have a multi-line code area with colours and line numbers, Open and Save
  dialogs, keys like F5, or a way to run another program and read what it shows. Adding those is weeks of work.
  Once they exist, Studio can be rewritten in Alankar. Until then, the C is kept small and plain.
- **Tkinter**: the release's Python (Python's embeddable build) has no Tkinter. Adding it means about 12 MB of
  Tcl/Tk files, a slower start, and a look that doesn't match Windows.
- **Electron or a web view**: hundreds of MB, or a dependency on WebView2. Neither fits "light on memory".

## Linux (next)

The same window, written in C against **GTK 4** with **GtkSourceView 5**. Both are LGPL-2.1-or-later, used through
dynamic linking only, so no GPL code is involved. GtkSourceView gives line numbers, undo, and colouring by a
language file. Alankar's language file (`alankar.lang`) is made from the pattern table, as keywords.h is on Windows.

- **Build:** with the release's Zig (`zig cc`), against the system's GTK headers. It is built on the release
  machine (WSL Ubuntu 24.04), as the Linux release is.
- **Running a program:** `g_subprocess_new` with stdout and stderr merged and stdin piped. Its output is read
  asynchronously on the main loop. Stop sends SIGTERM to the process group, then SIGKILL after 2 seconds.
- **Desktop integration:** the Linux package installs `~/.local/share/applications/alankar-studio.desktop` (with
  the logo as `alankar.png` under the hicolor icon theme) and a MIME type `text/x-alankar` for `*.alk`. Both are
  per user, with no root. They are removed when Alankar is removed.
- **If GTK 4 isn't present** (servers, minimal systems): `alankar studio` says so and gives the one command that
  installs it for that distribution (`sudo apt install libgtk-4-1 libgtksourceview-5-0` on Ubuntu or Debian). It
  never runs `sudo` itself. Programs still run with `alankar run`.
- **Tests:** the same `--test-run FILE OUT` mode as on Windows, run under `xvfb-run` in the Linux suite, with a good
  program, a mistake, and non-English text.
- **Checks before it ships:** start time under 2 s and memory measured on the WSL machine. A screenshot of a demo
  running and of a mistake shown. The licences of GTK and GtkSourceView added to THIRD_PARTY_NOTICES.md.

## Ask AI (for 0.1.1, the owner's request of 2026-12-10; built 2026-12-10)

**Built** as `studio/windows/ask_ai.c` (included in studio.c), `alankar ask-ai` (`alankar/tools/ask_ai.py`),
`alankar/ai/providers.py` and `alankar/ai/keys.py`; tested in `tests/test_studio_ask_ai.py`. Where it differs from
the plan below:
- Studio does the window work; the asking is `alankar ask-ai write`, which Studio runs in the background (Stop ends
  it). It uses Python's own `urllib`, not WinHTTP: no new library either way, and it reuses `alankar write`'s
  checker loop (the checker's mistakes go back to the AI, up to 3 tries).
- Claude and OpenRouter get `alankar write`'s full guide (about 45,000 tokens). A model on this computer gets a short
  one (`alankar/ai/compact.py`, at most about 8,000 tokens): the main rules, the everyday sentences and maths from
  the pattern table, seven worked programs the tests check, then whatever the request's own words point at. It has
  5 tries instead of 3, and each round of fixing sends only its latest program and its mistakes, with examples of
  the sentence a line it got wrong seems to start. `ALANKAR_AI_GUIDE=short` or `full` chooses either guide for any
  provider (for comparing them).
- Time limits: 180 s for each answer from a cloud AI, 600 s from a model on this computer (60 s was too short for
  a local model reading the guide).
- A thinking model's `<think>...</think>` is removed; only what follows it can reach the editor, and thinking that
  ran out gives a plain error, not a program.
- Settings: `HKCU\Software\Alankar\Studio` (AskAI, AIProvider, AIModel), removed on uninstall. Keys stay in
  Credential Manager after an uninstall (they're the person's; AI settings > Remove key deletes one).
- Before Send there is a "See the cost" press: the cost is worked out for exactly what is typed, and typing again
  asks for it again.
- Linux (libsecret) comes with Studio for Linux.

An "Ask AI" panel: you describe what you want in plain English, and an AI writes the Alankar program into the
editor.

**Providers:**
- Anthropic (Claude) and OpenRouter, with your own API key;
- local models through Ollama and LM Studio, as the free option. They run on your own computer, with no key and
  nothing sent out.

**The owner's rules (all must hold):**
1. **Off by default.** The panel does nothing until you turn it on in Settings and choose a provider.
2. **Your own keys, entered in Settings.** Keys are stored only in Windows Credential Manager (`CredWriteW`,
   generic credentials, `Alankar Studio/<provider>`). They are never stored in files, settings, logs, output, test
   records or git, and never shown again in full: the field shows `sk-...last4`. On Linux the plan is libsecret,
   the Secret Service. If that is missing, AI with a key is off; local models still work.
3. **Before anything is sent, Studio shows** the provider, the exact model, and a rough cost: the tokens in, from
   the prompt and the language guide, and a cap on the tokens out, times the model's listed price. Prices are kept
   in a small dated table in the release, and Studio says they're from that date. Local models show "free, on this
   computer". The person presses Send.
4. **AI-written code is never run by itself.** It goes into the editor, replacing the selection or as a new
   program (Ctrl+Z undoes it). Nothing runs until the person presses Run. A checker pass (`alankar check`) may show
   mistakes in red; that only checks the program and runs none of it.
5. **Studio works fully offline without it.** No network call happens unless Ask AI is on and Send is pressed.
   With no connection, Ask AI says so; everything else carries on.

**How:**
- HTTPS through WinHTTP on Windows; no new libraries, no GPL. Local models are reached at `http://localhost`:
  Ollama's `/api/chat`, and LM Studio's OpenAI-compatible `/v1/chat/completions`.
- The prompt carries a short guide to Alankar's sentences, made from the pattern table (as keywords.h is), and
  asks for a program only.
- Requests time out after 60 s, and Stop cancels one.
- Errors are named plainly: a bad key, no credit, a model not found, Ollama not running.

**Tests:**
- against a local fake server, with no real keys anywhere in tests;
- nothing is sent while Ask AI is off;
- the key never appears in any file Studio writes;
- AI code is never run without Run;
- the cost is shown before Send.

## What is tested

`tests/test_studio.py`:
- the coloured words are the language's own;
- the header is valid C;
- Studio includes only Windows' own headers;
- the installer's shortcuts, desktop box and `.alk` type are in place;
- a release carries Studio;
- on Windows, a real build is a window program under 2 MB, and runs a good program, shows a mistake with its line,
  and passes non-English text through unchanged.

The clean-VM test installs the release, then checks the Start menu, a double-clicked `.alk` file, a demo from
Examples and a mistake, with screenshots.

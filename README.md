![Alankar: write it in plain English, run it at machine speed](installer/branding/alankar-banner-1280x640.png)

# Alankar

**Alankar is a programming language you write in plain English sentences**, one sentence a line, with no symbols
to learn: `show "Hello"`, `add 1 to total`, `for each score in scores:`. It turns your program into a real,
fast program for your computer, with nothing else needed to run it, on Windows and Linux. The same sentences
grow from a first "hello" to windows and buttons, websites, games, files, AI, 3D designs and robots, and when you
make a mistake, it tells you in plain English what is wrong and how to fix it.

```alankar
scores is a list of 72, 91, 85
total is 0
for each score in scores:
    add score to total
show "Total: " joined with total
show "Average: " joined with total divided by the length of scores with 1 decimal place
if the average of scores is at least 80:
    show "Well done!"
```

```output
Total: 248
Average: 82.7
Well done!
```

## Install

Alankar comes as one download with everything it needs inside: no Python, Git or compiler of your own. The
programs it builds don't need Alankar to run.

**On Windows 10 or 11 (64-bit):** download `alankar-0.1.5-windows-x64.exe` from
[the 0.1.5 release](https://github.com/hackingnuts-dev/alankar/releases/tag/v0.1.5) and run it. It installs for
you alone, with no administrator rights, and puts `alankar` on your PATH. It adds Alankar Studio and an "Alankar"
shortcut to the Start menu. Windows SmartScreen may warn about an unknown publisher: the installer isn't
code-signed yet. Already on 0.1.0, 0.1.1, 0.1.2, 0.1.3 or 0.1.4? Run `alankar upgrade`.

**On Linux (64-bit x86-64):** download `alankar-0.1.5-linux-x64.tar.xz` from
[the same release](https://github.com/hackingnuts-dev/alankar/releases/tag/v0.1.5) and unpack it:

```
tar -xf alankar-0.1.5-linux-x64.tar.xz
./alankar/bin/alankar doctor
```

**Then, in a new terminal:**

```
alankar doctor
alankar demos
```

`alankar doctor` checks that everything Alankar needs is here, and ends with "Everything Alankar needs is here".
It also lists the pillars (AI, games, speech and others) that aren't installed yet: each downloads the first time
a program needs it, says its size and licence, and asks first. `alankar demos` builds and runs five small
programs.

**Alankar Studio (Windows):** open it from the Start menu, or double-click an `.alk` file. Write a program and
press Run (F5): what it shows appears below, and a mistake's line is marked in red. Examples has the five demos.
Each program opens in its own tab, with its own output and run, so one can run while you edit another: Ctrl+T
for a new tab, Ctrl+W to close one, Ctrl+Tab to move between them. Studio reopens your tabs next time. It works
offline.

**Debugging in Studio:** press Debug (Ctrl+F5) to go through a program a line at a time. Click a line number to
put a breakpoint there (a red dot), and it pauses before that line; with none, it pauses before the first. While
it is paused, the line is yellow, and beside the Output Studio says in plain English what the line does ("Adds n
to total: total becomes total plus n") and lists every name's value, with any that just changed in green and what
it was. Step (F10) does one line; Continue (F5) goes on to the next breakpoint. A mistake that stops the program
offers Fix with AI.

**Ask AI (in Studio, off until you turn it on):** describe a program in plain English (Ctrl+K), and an AI writes
it into the editor. Use your own Claude or OpenRouter key, kept only in Windows Credential Manager, or a free model
on your own computer through Ollama or LM Studio. Studio shows the model and a rough cost before anything is
sent, Alankar's checker asks the AI to fix its mistakes, and nothing runs until you press Run. **Fix with AI**
(Ctrl+Shift+K) fixes the program in the editor: say what it should do, and the AI tries until the checker finds
no mistakes and the program runs for 10 seconds without a problem (a game hidden). Those test runs are said
before you press Send, with a box to untick; the fix isn't saved until you press Run, and Ctrl+Z undoes it.
Whatever the AI sends back is shown first as changes, red lines out and green lines in, to **Apply all, Apply
selected or Reject**, so nothing you didn't ask for slips in. Both can take **pictures and short videos**: paste
a screenshot (Ctrl+V), drop files, or press "Add picture or video". A video (MP4 or GIF, up to 30 seconds) becomes
a few key frames, since AI models read pictures, not video. Each shows as a small preview with a ✕, so you see
exactly what will be sent; the cost shown includes them, and a model that can't see pictures is named, with ones
that can, instead of being sent them. Fix with AI can also add a picture of what the game showed in its own
hidden test run.

**AI assistants (`alankar mcp`):** Claude Code, Claude Desktop, Codex and VS Code can write, check, build, run
and package Alankar programs through Alankar's MCP server. `alankar new my-app` makes a project ready for them.
Programs run only in a sandbox, and only after you say yes. See [AI assistants](docs/ai-assistants.md).

**The editor:** any text editor works. VS Code with Alankar's extension (`alankar-0.4.1.vsix`, in the same
release: Extensions, the `...` menu, Install from VSIX) colours your sentences, completes them as you type, and
underlines mistakes.

## Build from source (for contributors)

To work on Alankar itself, run it from its source. This needs Python 3.11 or newer.

**On Windows:**

1. Install Python from [python.org](https://www.python.org/downloads/), and Git.
2. Install Microsoft's C++ build tools (free), which Alankar uses to make Windows programs:
   `winget install Microsoft.VisualStudio.BuildTools --override "--passive --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"`
3. Get Alankar and install it, in PowerShell:

   ```
   git clone https://github.com/hackingnuts-dev/alankar.git
   cd alankar
   py -3 -m venv .venv
   .venv\Scripts\python -m pip install --require-hashes -r requirements.lock
   .venv\Scripts\python -m pip install --no-deps -e .
   .venv\Scripts\activate
   alankar doctor
   ```

**On Linux** (x86-64; nothing needs `sudo`):

```
git clone https://github.com/hackingnuts-dev/alankar.git
cd alankar
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv venv --python 3.14 ~/.venvs/alankar
~/.local/bin/uv pip sync --python ~/.venvs/alankar requirements.lock
~/.local/bin/uv pip install --python ~/.venvs/alankar --no-deps -e .
source ~/.venvs/alankar/bin/activate
alankar doctor
```

`alankar doctor` checks everything Alankar needs, and for anything missing, says the exact command that fixes it.
The VS Code extension's source is in `editor/vscode`.

## Your first program in 5 minutes

1. Make a file called `hello.alk`, and write in it:

   ```alankar
   ask "What is your name?" and call it name
   show "Hello, " joined with name joined with "!"
   ```

2. In a terminal, in the same folder, run it:

   ```
   alankar run hello.alk
   ```

3. Type your name and press Enter. If you type `Asha`:

   ```input
   Asha
   ```

   ```output
   What is your name? Hello, Asha!
   ```

4. Make a mistake on purpose: change `show` to `shwo` and run it again. Alankar says:

   ```alankar mistake
   ask "What is your name?" and call it name
   shwo "Hello, " joined with name joined with "!"
   ```

   ```error
   Line 2: 'shwo "Hello, " joined with name joined with "!"'. I don't recognise this sentence. Did you mean 'show'?
   ```

5. `alankar build hello.alk` makes `hello.exe` (on Linux, `hello`): a program you can give to anyone, which runs
   without Alankar.

Then carry on with [the lessons](docs/learn/01-first-program.md).

## Five demos

[examples/demos](examples/demos) has five programs, each under 50 lines: a desktop app, AI on the graphics card,
a small website, speed against C++, and a 3D model for printing. `alankar demos` builds and runs them all, and
[What is Alankar?](docs/what-is-alankar.md) says it in one page.

## What you can build

Each area of Alankar is called a **pillar**. All of them work with the same kind of sentences:

- **Programs that talk in the terminal:** questions and answers, calculations, text, lists and tables.
- **Files and folders:** saving and reading files, spreadsheets (CSV), tidying folders with a preview and undo.
- **Windows and buttons:** desktop programs with buttons, text boxes, lists and menus.
- **Websites:** a program that is a website, with forms, live connections, and records kept between visits.
- **The internet:** getting web pages and web APIs, reading and writing their JSON, sending data, secure
  connections.
- **AI:** asking an AI (OpenRouter) from inside a program, and neural networks that learn, on the graphics card
  when there is one (LibTorch).
- **Games:** windows drawn 60 times a second, sprites, keys, controllers, sounds and music (raylib).
- **Sound, music and speech:** playing notes and tunes, recording, pitch and tempo, reading text aloud.
- **Video and pictures:** playing and editing video, finding faces and objects in pictures.
- **Documents:** making PDFs with tables and charts, reading PDFs, printing.
- **Design and 3D:** solid shapes with holes and rounded edges, saved for 3D printing (OpenCASCADE).
- **Schedules:** steps that run every day at 9am, even after a restart, and notifications.
- **Security:** encrypting files, signing and checking with keys (libsodium).
- **Maps:** places, routes and distances, and maps drawn from map data.
- **Science and maths:** matrices, statistics, algebra, and Python's libraries when you need them.
- **Healthcare (for learning):** medical scans and health records, as an educational tool.
- **Robots and boards:** simulated robots in 3D, and real boards (Arduino, ESP32, Raspberry Pi Pico).
- **The computer itself:** running other programs, using their windows, and even a small operating system.

## Windows and Linux

Alankar, and the programs it builds, need **Windows 10 or 11** (64-bit; older Windows isn't supported), or
64-bit Linux.

Every pillar works on both **Windows** (10 and 11, x86-64) and **Linux** (x86-64, including WSL), and the tests
run on both. A program for Linux is usually one file that runs on any Linux from 2012 on, with nothing installed.
Programs that use bigger libraries (LibTorch, OpenCASCADE, FFmpeg) get exactly the files they need placed beside
them. What works, and how, is in [Alankar on Linux](docs/linux-status.md).

## Speed

Alankar builds real machine code with LLVM, so programs run as fast as C++. On six standard tasks (sorting,
matrices, primes, a physics simulation, text and files), compared with C++ on the same computer:

| | Alankar takes, overall |
| --- | --- |
| Against Microsoft C++ (`cl /O2`), Windows | 0.56 times as long |
| Against clang C++ (`-O3 -march=native`), Windows | 1.00 times as long |
| Against clang C++ (musl), Linux | 0.92 times as long |

Each task is within 10% of clang, or faster. The full tables: [Windows](bench/RESULTS.md),
[Linux](bench/RESULTS_LINUX.md); `alankar bench` runs them on your computer.

## Learn more

- **[The lessons](docs/learn/01-first-program.md):** ten short lessons from zero, with exercises and answers.
  1. [Your first program](docs/learn/01-first-program.md)
  2. [Values and text](docs/learn/02-values-and-text.md)
  3. [Decisions](docs/learn/03-decisions.md)
  4. [Repeating](docs/learn/04-repeating.md)
  5. [Lists and tables](docs/learn/05-lists-and-tables.md)
  6. [Your own sentences](docs/learn/06-your-own-sentences.md)
  7. [Files](docs/learn/07-files.md)
  8. [Windows and buttons](docs/learn/08-windows-and-buttons.md)
  9. [The internet and data](docs/learn/09-internet-and-data.md)
  10. [Putting it together](docs/learn/10-putting-it-together.md)
- **[The cookbook](docs/cookbook/index.md):** short recipes for common jobs: read a CSV, make a window, call a
  web API, use AI, make a PDF, and more.
- **[The reference](docs/reference/index.md):** every sentence in Alankar, by topic, with examples.
- **[Concepts](CONCEPTS.md):** Alankar compared with Python, Java and Rust, concept by concept.

Every example in the README, the lessons and the cookbook is built and run by Alankar's tests, and what it shows
is checked, so the documentation is always right. The reference is made from Alankar's own sentence table, so it
is never out of date.

## Licence

Alankar is free and open source, under the [Apache License 2.0](LICENSE): you may use, change and share it,
also in commercial work, as long as you keep its copyright notice and [NOTICE](NOTICE). Copyright 2026 ALANKAR
SHARMA. The programs you build with Alankar are yours. The libraries that pillars download (LibTorch, FFmpeg,
OpenCASCADE and others) keep their own licences, listed in `docs/*-licences.md`.

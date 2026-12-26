# Changelog

All notable changes to Alankar. Versions follow semantic versioning: from 0.1 on, existing programs keep working,
and anything being replaced gives a deprecation warning for at least one release first.

## 0.1.5 (not released yet)

- **Resizable game windows.** `create a resizable game window showing "Coin Run", 960 by 540` makes a window the
  player can drag bigger or smaller, or maximize. The game keeps its own size: it is shown as big as fits, with
  black bars at the sides or at the top and bottom, and `the screen width`, positions and the mouse stay in the
  game's own pixels. A press on a black bar isn't a click.
- **Full screen.** F11 switches any game window to full screen (without its edges) and back, unless the program
  uses the F11 key itself. `switch to full screen` and `leave full screen` do it from the program; they need a game
  window, and building refuses them in a program without one.
- **In a browser** (`alankar build for web`), a resizable game fits the page, with the same bars and the mouse
  worked back the same way. A page may only go full screen just after a key press or a click, so `switch to full
  screen` waits for one; F11 stays the browser's own.
- **Unchanged games look the same:** a window that isn't resized draws straight to the screen as before (Coin Run's
  120th frame is byte-for-byte the same as before this change).
- The AI's rules for games know resizable windows and full screen, and the cookbook's "make a game" page says how.

## 0.1.4 (2026-12-17)

- **A game's missing pictures and sounds, in plain words, with a button.** When a game names a picture or sound
  that isn't in its folder, the warning now says "player.png isn't in your game's folder; Alankar can make one for
  you", and how: in Studio, press "Create the missing pictures and sounds"; in a terminal, `alankar assets make
  "player.png"`. Until it is there, the game carries on without it, as before.
- **Studio's "Create the missing pictures and sounds" button.** After a run whose game said a picture or sound is
  missing, an amber button shows in the Output's title row. Pressed, it makes a stand-in for each one (as Run >
  Create placeholders does); if the game is still running, it is stopped first. Each tab has its own; it goes
  away when the next run starts.
- **Fix with AI and missing files.** An AI can't make pictures or sounds, so when the last run said some are
  missing, Fix with AI first asks whether to create them: Yes makes them on your computer (no AI is asked, nothing
  is sent, and it costs nothing); No sends the program to the AI as before; Cancel does neither. This works even
  with Ask AI off.
- **No OpenGL 3.3: the friendly message comes first.** raylib's two technical lines ("GLFW: Failed to initialize
  Window", "SYSTEM: Failed to initialize platform") are no longer shown before it; `ALANKAR_GAME_LOG=1` shows
  them.
- **`alankar upgrade`:** its output never stops on a character the terminal can't show (a redirected output on
  Windows stopped on a ✕ in 0.1.3's list); for the few seconds the list of versions is being replaced, it asks
  again after 5 and 15 seconds, then says honestly that the list wasn't there just now, instead of "no internet
  connection?". The list is now replaced without a gap (`python -m alankar.tools.release versions-publish`).
- **A hidden test run of a game** (Fix with AI's tries, "Include what the game showed", `alankar probe`) may take a
  minute of real time for its 10 seconds of game time, for a busy or slow computer; a game that hasn't finished by
  then is stopped and said to be stuck, instead of counted as running well.
- **A picture or sound added to a game's folder is seen at the next Run.** `alankar run` (and Studio's Run) keeps
  what it built, and builds again only when something the build depended on has changed. Since 0.1.1, a game's
  pictures and sounds that were only looked for weren't counted, so after the missing file was added, the next Run
  reused the old build and still said it was missing (until the program's text changed). Whether each one is
  there, and what it holds, now counts too.
- **The Linux download's helper scripts** in `python/bin` (which Alankar doesn't use) no longer begin with the
  path of the folder the release was built in, so they start wherever Alankar is unpacked.

## 0.1.3 (2026-12-15)

- **A debugger in Studio, for beginners.** Debug (Ctrl+F5) runs the program and pauses before each breakpoint (click
  a line number, or F9; a red dot) and each 'pause here' line, or before the first line when there are none (F10
  starts there too). The line it is paused before is yellow; the Debug panel beside the Output says what that line
  does in plain English, with the program's own names in it, and lists every name with its value and kind, a value
  that changed in the last step in green with what it was. Step (F10) does one line, Continue (F5) goes on, Stop
  (Shift+F5) ends it; questions are answered in the Answer box as in a run. Breakpoints move with their lines when
  lines are put in or taken out above them, and each tab has its own. The code can't be changed while it is being
  debugged. A mistake that stops the program offers Fix with AI. Underneath it is the same debug mode as
  `alankar debug` and VS Code's debugger; `alankar debug --studio` is what Studio starts.
- **A ✕ on every Studio tab**, highlighted under the mouse, and Close tab (Ctrl+W) and Close other tabs in the File
  menu and in a right-click menu on a tab. A changed program still asks whether to save it first.
- **Pictures and short videos in Ask AI and Fix with AI.** Paste a screenshot (Ctrl+V), drop files on the window,
  or press "Add picture or video": PNG, JPEG, BMP and GIF pictures, and MP4 or GIF videos up to 30 seconds. AI
  models read pictures, not video, so Studio looks at a frame every half second and keeps up to four, across the
  whole video, each the one that changed most in its part of it. Every picture shows as a small preview with a ✕
  to remove it, so you see exactly what will be sent. Pictures are made no bigger than the model takes (1568
  pixels on the longer side for Claude and OpenRouter, 1024 for a model on your computer), and the cost shown
  before Send includes them. A model that can't see pictures (DeepSeek-R1-8B, say) is named in red, with ones that
  can (Claude, a vision model on OpenRouter, or a free one in LM Studio or Ollama such as Qwen3-VL-8B), and
  nothing is sent to it. Fix with AI's "Include what the game showed" runs the game hidden for 10 seconds and adds
  its last frame, to see before you send. Nothing is sent until you press Send; the pictures are kept only while
  the window is open, written to Studio's temporary files for the one request, and deleted when it is done.
- **The AI's changes are shown before they go in.** What Ask AI or Fix with AI sends back opens first in "Review
  the AI's changes": each change a ticked row, and below, its lines as a diff, red (-) for a line taken out and
  green (+) for one put in, with two unchanged lines around it. Apply all, Apply selected (only the ticked
  changes) or Reject; Ctrl+Z undoes what was applied. So the AI can't slip in a change you didn't ask for, and its
  instructions now say to change only what was asked and leave every other line exactly as it is. An answer that
  comes for a tab you aren't looking at waits until you open that tab.
- **A website whose port is taken says which program has it, and a port that is free.** "serve a website on port
  8000" when another program already listens there stops with: "The website can't use port 8000: another program,
  NAME (process N), is already using it. Close that program, or choose another port: 'serve a website on port
  8001' (port 8001 is free now)." Windows says which program it is; on Linux, or when Windows won't say, it is
  "another program". `alankar demos` checks the website demo's port first and, if another program has it, runs
  the demo on a free one, saying so, and no longer mistakes another program's answers for the demo's.
- **A game on a computer without OpenGL 3.3 says what is missing and what to do**, instead of GLFW's "WGL: The
  driver does not appear to support OpenGL": "The game window couldn't be opened: it needs OpenGL 3.3, and this
  computer's graphics driver offers only OpenGL 1.1 (GDI Generic). What to do: install the driver for the
  graphics card from its maker (NVIDIA, AMD or Intel), or from Windows Update; ... In a virtual machine, turn on
  its 3D acceleration; over Remote Desktop, run the program on the computer itself." `alankar doctor` now says
  which OpenGL the graphics driver offers.
- **LibTorch for the processor on Windows.** On a computer without an NVIDIA graphics card, `alankar install ai`
  gets LibTorch built for the processor only (202 MB, instead of 3.81 GB for NVIDIA cards); `alankar install
  ai-for-processor` asks for it on any computer, as on Linux. Networks work the same, just more slowly.
- **Fixed: AI on a Windows computer without Microsoft's C++ runtime** (a clean Windows has none). In 0.1.0 to
  0.1.2, AI didn't work on such a computer: LibTorch's check in `alankar install ai` stopped with "MSVCP140.dll
  was not found", and a program using a network would have too. Upgrading is recommended. The runtime Alankar
  already carries (for 3D design) now goes next to such a program, and LibTorch's own tools find it. Found by the
  clean-VM test of 0.1.3.
- **Fixed: a bare-metal test could fail when four QEMUs started at once** ("Failed to find an available port").
  Alankar now listens first and QEMU connects to it, so no port is found free and then lost.

## 0.1.2 (released 2026-12-13)

- **Tabs in Alankar Studio.** Each program opens in its own tab, with its own output, Answer box and run, so one
  program can run (or wait for an answer) while you edit another. Ctrl+T opens a new tab, Ctrl+W closes one,
  Ctrl+Tab moves between them. Studio reopens your tabs next time, and opening an `.alk` file while Studio is open
  adds a tab to it rather than starting a second Studio.
- **Fix with AI in Studio** (AI > Fix this program with AI, Ctrl+Shift+K): the AI fixes the program in the
  editor, whoever wrote it. It is sent the whole program, every mistake Alankar's checker finds, what went wrong
  when it last ran, the files in its folder and, if you say, what it should do. Each try is checked, then
  test-run for 10 seconds (a game hidden), until it works or the tries run out. A game's test run looks at a frame
  each second, so a game that runs but draws nothing (one colour all over) counts as a problem, not as working
  (`alankar probe` does the same). The test runs are said before you press Send, with a box to untick. The Fix with
  AI and Ask AI windows fit their text at any display scaling. Alankar's own sure fixes ('-' to 'minus', '<=' to
  'is at most') come first, without the AI. When the mistakes are on a few lines of a longer program, the AI is
  asked for just those lines, so it can't rewrite the rest. A try that isn't better is dropped, and if none is
  better, the program is left as it was. The fix isn't saved until you press Run, and Ctrl+Z undoes it. Ask AI's
  rules stand: off until you turn it on, the model and a rough cost shown before Send.
- **The AI writes better games.** Ask AI and Fix with AI are shown how Alankar games are written: the rules, the
  built-in sounds and pictures, and two worked games (a run-and-gun and a catching game).
- **A game with a missing sound or picture still runs.** It says once which file is missing and carries on: a
  missing picture shows as a magenta and black check, a missing sound plays nothing. `alankar check` warns about
  it, not as a mistake.
- **Built-in sounds and pictures for games**, made by Alankar and free to use in any program (Apache 2.0): 7
  sounds (beep, shot, hit, explosion, jump, coin, powerup) and 9 pictures (player, enemy, bullet, tile, coin,
  heart, explosion, powerup, and a 960 by 540 background). `alankar assets` lists them, `alankar assets make
  boom.wav` makes one (the name chooses which), and `alankar assets missing game.alk`, or Studio's Run > Create
  placeholders, makes each one a game names but doesn't have.
- **A question waits in Studio's Answer box.** When a program asks something, the cursor goes to the Answer box,
  which is highlighted, and the program waits for you; a wrong answer ("abc" for a number) is asked again with a
  friendly message. After the run, the cursor goes back to the code.
- **Fixed:** the letter keys in games (`when the x key is pressed`) now work, and `alankar run` no longer loses
  what a game shows in the terminal.
- **Coming in 0.1.3:** a beginner-friendly debugger in Studio, LibTorch's processor build on Windows (a much
  smaller download for a computer without an NVIDIA card), and the plan for games in a browser.

## 0.1.1 (2026-12-11)

- **`alankar upgrade`** says "You're on the latest version (0.1.1). Alankar Sharma is working on the next one! 🚀"
  when there is nothing newer. When the list of versions can't be read, it says "Couldn't check for updates: no
  internet connection? Alankar Sharma is working on it.", with the reason on the next line.
- **The Alankar logo (Akshara)** is the installer's icon, Add/Remove Programs' icon and the wizard's pictures. The
  installer now has a welcome page, and adds an "Alankar" Start-menu shortcut that opens `alankar interactive`. The
  logo is © 2026 Alankar Sharma, all rights reserved; the Apache licence covers the code only (NOTICE).
- **Alankar Studio** (Windows): write a program and press Run (F5), with no terminal. Line numbers, colours for
  Alankar's words, what the program shows in a panel below, and a mistake's line in red (double-click it to go
  there). It has an Answer box for programs that ask, File (New, Open, Save, Save As) and Examples (the five
  demos). The installer adds an "Alankar Studio" Start-menu shortcut, a desktop shortcut if you tick the box, and
  makes double-clicking an .alk file open it in Studio. `alankar studio [file]` opens it too. It is a small Windows
  program (about 0.5 MB) built with Alankar's own Zig: it works offline and needs no downloads. Linux comes next.
  After a run it says how long building and running took ("Built in 0.40 s · Ran in 0.13 s"), its output wraps
  to the panel's width, and the installer's last page has a ticked "Launch Alankar Studio" box.
- **Ask AI in Alankar Studio** (AI menu, Ctrl+K): describe a program in plain English, and an AI writes it into
  the editor. It is off until you turn it on in AI > AI settings. You choose Claude or OpenRouter with your own key
  (kept only in Windows Credential Manager, and shown only as `sk-...abcd`), or a free model on your own computer
  through Ollama or LM Studio. Before anything is sent, Studio shows the model and a rough cost from a dated price
  list, and waits for Send. Alankar's checker looks at what the AI wrote and asks it to fix mistakes (up to 3
  tries; 5 for a model on your computer, which gets a short guide of the main rules, sentences and worked
  programs, and is shown examples of each sentence it got wrong); a thinking model's thinking is left out. The program goes into the editor (Ctrl+Z puts back what was
  there), and nothing runs until you press Run. Without it, Studio works as before, offline.
- **`alankar run` builds for speed and starts at once the second time.** It builds the program as `alankar demos`
  does (fully optimised, for this computer), and keeps what it built in ~/.alankar/cache/runs: the same program
  runs again without being built again. It is used only if everything is exactly as it was: the program's text
  and place, Alankar's version and files, the build settings, this computer's processor, and every file the
  program uses; anything different is built again, and a saved program that is missing or damaged is quietly
  built again. At most 200 MB is kept (`ALANKAR_RUN_CACHE_MB` changes it; 0 keeps none), the least recently run
  going first. `alankar clear-runs` deletes them. A program that needs files beside it (a game's DLLs, say) is
  built each time, as before.
- **The AI connector, `alankar mcp`:** AI assistants (Claude Code, Claude Desktop, Codex, VS Code) can write,
  check, build, run, test and package Alankar programs on your computer through it. It is an MCP server that
  comes with Alankar, so there is nothing to install. They work in one folder; a program runs only in a sandbox,
  and only after you say yes. `alankar new my-app` makes a project ready for them: a first program, the rulebook
  and the settings that connect each assistant. `alankar rulebook` shows the rules an assistant follows to write
  correct Alankar, made from the language itself, and `alankar mcp --settings` shows the settings for this
  computer. How to connect each assistant: [docs/ai-assistants.md](../ai-assistants.md).
- **`alankar doctor` is plain about AI on a computer without an NVIDIA card.** It no longer just says "CUDA"; it
  says: "AI training (LibTorch) is built for NVIDIA cards for now. Without one, networks run on the processor,
  more slowly, and everything else works. A version made for any computer is coming in 0.1.2."
- **Fixed: HTTPS on a new Windows computer.** `alankar upgrade`, pillar downloads and Ask AI's Claude and
  OpenRouter now check certificates the way Windows does, so Windows fetches a root certificate it doesn't have
  yet. Before, on a fresh Windows, the first of them could fail with "CERTIFICATE_VERIFY_FAILED" until another
  program had fetched that root. Certificates are always checked, as before.
- **Coming in 0.1.2:** LibTorch's processor build on Windows, a much smaller download for a computer without an
  NVIDIA card.

## 0.1.0 (2026-12-09)

The first public release.

### One download, nothing else installed

- **Windows:** an installer for Windows 10 and 11 (x86-64). It installs for you alone, with no administrator
  rights, and puts `alankar` on your PATH. Download 118.2 MB, installed about 640 MB.
- **Linux:** a `.tar.xz` for 64-bit Linux (glibc 2.28 or newer; the AI pillar's LibTorch needs 2.32 or newer).
  Unpack it and run `alankar/bin/alankar`. Download 122.8 MB, unpacked about 690 MB.
- **What's inside:** Alankar's own Python (private to it), LLVM (llvmlite) and Zig, which build programs. On
  Windows it also carries OpenCASCADE, whisper.cpp and Microsoft's C++ runtime, prebuilt. No Git, no compiler and
  no Python of your own are needed.
- **Pillars on demand:** a program that needs a pillar that isn't installed (AI, games, media and others) offers
  to install it. The offer says the size and licence and asks first, then the build carries on.
- **`alankar bundle FOLDER` and `alankar install --from FOLDER`:** every pillar on a USB drive, for a computer
  with no internet. Each file is checked against its pinned SHA-256.

### New commands

- **`alankar upgrade`** updates Alankar itself:
  - It reads a list of versions signed with the project's key, and shows what changed, the size and the licences.
  - It asks, then switches only after the new version passes its own check (`alankar doctor --core`).
  - `alankar upgrade --back` returns to the version before.
- **`alankar pack`:** signed add-on packs (`add`, `list`, `check`, `remove`, `trust`, `make`, `zip`). A program
  uses one as a package.
- **`alankar demos`:** builds and runs the five demos in `examples/demos`.
- **`alankar doctor --core`:** checks only Alankar's own core.
- **`alankar doctor`** shows a pillar that isn't installed yet as "not yet" (it downloads the first time a program
  needs it, and asks first), and answers 0 when everything else is fine. Real problems still fail.

### Security

- Releases and the list of versions are signed with minisign (Ed25519). The project's public key is
  `alankar/toolchain/alankar-signing.pub`, key number 3158CAE1E2DD2F8B. Alankar checks signatures itself, with
  the libsodium it ships.
- The release builder refuses to publish if any secret key is in the repository or the release.

### The VS Code extension 0.4.1

- It finds the installed Alankar (and the version in use), and starts its Python isolated (`-I`).

### Also in this release

The language and its pillars, as built since 30 November 2026: see the README, the lessons, the reference and
[the roadmap](../plan-roadmap-2027.md).

### Tests

Both full suites at d630eca, the release's commit, on 2026-12-09:
- **Windows:** 2416 passed, 0 failed, 58 skipped.
- **Linux** (a fresh clone, Ubuntu in WSL): 2359 passed, 0 failed, 115 skipped.

The installer on a clean Windows 11 Home (VirtualBox, unactivated, local account): installed, on the PATH,
version 0.1.0, `alankar doctor` answered 0 ("Everything Alankar needs is here"), a program built and run, the demos (4 ran, 0 failed, AI skipped without its pillar), and
uninstalled with nothing left but the user's `.alankar` cache.

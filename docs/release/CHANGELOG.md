# Changelog

All notable changes to Alankar. Versions follow semantic versioning: from 0.1 on, existing programs keep working,
and anything being replaced gives a deprecation warning for at least one release first.

## 0.1.1 (not released yet; the date is added when it is published)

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

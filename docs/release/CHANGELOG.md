# Changelog

All notable changes to Alankar. Versions follow semantic versioning: from 0.1 on, existing programs keep working,
and anything being replaced gives a deprecation warning for at least one release first.

## 0.1.1 (not released yet)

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
- Still to come in 0.1.1: on Windows without an NVIDIA card, AI gets LibTorch's processor build, and `alankar
  doctor` names it.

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

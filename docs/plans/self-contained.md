# Plan: Alankar that needs nothing else installed

**Status:** a plan for review. Nothing here is built yet.

**The goal.** A person downloads one file, runs it, and can build every kind of Alankar program. They don't need
Python, Git, Microsoft's C++ Build Tools or administrator rights.

**The hard rule.** Alankar stays exactly as capable as it is today:
- no feature is lost;
- every pillar works the same;
- speed is the same or better.

Any trade-off is brought to the owner before it is made.

## What Alankar needs today, and what replaces it

| Today the person installs | Used for | Replaced by |
| --- | --- | --- |
| Python 3.11+ | running the compiler; the Python pillar | a private Python inside Alankar (part 1) |
| Visual Studio Build Tools and the Windows SDK (about 3 to 6 GB, needs admin) | linking every Windows program (`link.exe`, the static C runtime `libcmt`/`libucrt`); compiling the C bridges with `cl`; `rc.exe`; building OpenCASCADE and whisper.cpp from source during `alankar install design` and `install speech` | Zig, which Alankar already carries, with its `lld-link`, the MinGW-w64 runtime and `zig rc`; everything else built ahead, at release time (part 2) |
| Git | getting Alankar's source | not needed: the installer is the download (part 3) |
| pip and a virtual environment | installing llvmlite, ziglang and the language server's packages | unpacked by the installer, all pinned |

## 1. A private Python

**Windows.** Python's official *embeddable package* for 3.14:
- about 11 MB to download and 25 MB unpacked;
- PSF licence, made for shipping inside applications;
- it lives in Alankar's own folder; it isn't on PATH, isn't in the registry, and leaves no file associations.

**Linux.** There is no official embeddable Python, so this uses *python-build-standalone* (the builds `uv` already
uses in WSL). It is about 30 MB to download and 90 MB unpacked.

Before it is downloaded, its licences are checked file by file. In particular, whether its `readline` is GNU's (GPL)
or `libedit` (BSD). If it is GNU's, `readline` is left out: the compiler never uses it.

**The Python pillar.** It uses the same private Python. This is a **gain**: today a program that uses Python needs the
build computer's Python, so it doesn't run on a computer without one. The new plan puts the private Python beside
such a program, like LibTorch's files go beside an AI program, so it runs anywhere.

**Later: a compiler written in Alankar (no Python at all).** Estimate only, not part of this work:
- The compiler is about 31,000 lines of Python: reading 8,100, checking 7,000, translating 5,300, the LLVM back end
  4,000, the runtime helpers 6,600. The tools are another 21,000 (install, doctor, bench, the language server for VS
  Code, and the debugger).
- Moving the compiler would take about **9 to 15 months** of steady work. It has to grow alongside the Python one,
  passing the same 2,231 tests, until it can build itself.
- It would also remove llvmlite (120 MB): it could write LLVM's text form and give it to Zig's clang, which Zig
  already carries.
- What it saves: Python (25 to 90 MB) and llvmlite (120 MB) from the core.

## 2. The linker and the C runtime on Windows

Today, programs link with Microsoft's `link.exe` and the static C runtime (`libcmt.lib`, `libucrt.lib`). Microsoft's
licence doesn't let Alankar ship those to people. The replacement:

- **Linking:** Zig's `lld-link`, the LLVM project's linker for Windows. It reads the same objects LLVM makes
  today, and supports what Alankar uses:
  - the console and windowed subsystems;
  - the 256 MB stack;
  - the embedded Common Controls manifest;
  - debug information (PDB) for the debugger.
- **The C runtime:** MinGW-w64's start-up code (permissive licences), with the Universal C Runtime that is part of
  Windows 10 and 11 (`ucrtbase.dll`). Programs still need nothing installed on Windows 10 and 11.
- **Version information and icons:** `zig rc` instead of `rc.exe`.
- **The C bridges** (music, maps, scheduling, automation, documents, signals, the Python bridge and the rest): built
  at release time with Zig's clang for Windows. Users never compile anything. Each is held to the same warnings as
  today (an undeclared function is an error).

**Parts that stay built by Microsoft's compiler, made ahead** (none of them needs anything installed by the user):
- **The AI bridge (`torch_bridge.cpp`) and the design bridge (`alankar_design.dll`).** LibTorch's and OpenCASCADE's
  Windows libraries use Microsoft's C++ format (its name mangling and its C++ library), which Zig's clang can't link
  with. They are built at release time with Microsoft's compiler, as DLLs that carry their own C runtime. The design
  bridge is already a DLL. The AI bridge becomes one DLL beside the program, next to LibTorch's DLLs, which are there
  anyway.
- **OpenCASCADE and whisper.cpp,** built today on the user's computer by `alankar install`. They are built once at
  release time with the same pinned source and settings, and downloaded as files with a SHA-256:
  - OpenCASCADE: LGPL-2.1 with its exception, used as a DLL; its exact source is offered beside it, as the LGPL asks;
  - whisper.cpp: MIT.
- Where they are built: GitHub Actions' Windows machines, free for a public repository, with Microsoft's compiler
  already there. Each build records its compiler version.

**Speed.**
- The machine code of the program itself doesn't change: LLVM still makes it.
- What can change is the C runtime's own functions (`memcpy`, `malloc`, file writing) and the C bridges, now built by
  clang instead of Microsoft's compiler.
- These are measured, not assumed (see part 8).
- If anything is more than 3% slower and can't be won back, that part stays on Microsoft's compiler, built ahead as a
  DLL. Or, if that changes how programs are shipped (a DLL beside a program that is one file today), the owner is
  asked first.

**Linux** is already this way (Zig, musl, static programs). Only the bridges move: built at release time instead of on
first use.

## 3. Git

Users never need it. Alankar itself only calls Git in `alankar bench --against master`, a tool for developing Alankar.

## 4. Installers

**Windows: one installer `.exe` made with Inno Setup.**
- Free; its licence allows commercial use.
- It installs per user into `%LOCALAPPDATA%\Programs\Alankar`, with no administrator rights.
- It adds `alankar` to the user's own PATH and uninstalls cleanly from Settings.
- It carries version information.
- It is signed. **This needs a decision:** Microsoft's Artifact Signing takes individuals only in the US and
  Canada.
- Inno Setup is installed on the computer that makes releases, which needs your yes. Users don't need it.

**Linux.**
- First a `.tar.xz`: unpack it and run `./alankar/bin/alankar`.
- Then an AppImage (its runtime is MIT), built from the same files.

**winget:** later, once there are signed releases.

**`alankar doctor`** checks the installed Alankar with nothing else on the computer:
- it builds and runs a small program;
- it links a windowed one;
- it checks every installed pillar's files against their SHA-256.

**The VS Code extension** finds the installed Alankar, instead of a project's `.venv`.

## 5. A small core, and pillars on demand

**The core:** the compiler, Python, llvmlite (LLVM), Zig and the language server. Measured from today's files,
packed with LZMA:

| | Download | Installed |
| --- | --- | --- |
| Zig 0.17.1 (`zig.exe` 182 MB, its `lib` 217 MB) | | 399 MB |
| llvmlite (`llvmlite.dll`) | | 120 MB |
| Alankar, the language server's packages | | 9 MB |
| **those three, measured** | **90 MB** | **528 MB** |
| the private Python (estimate) | 11 MB (Windows), 30 MB (Linux) | 25 MB (Windows), 90 MB (Linux) |
| **core, total** | **about 100 MB** (Windows), 120 MB (Linux) | **about 555 MB** (Windows), 620 MB (Linux) |

Zig's headers for every operating system it can build for take 137 MB. Alankar only builds for Windows, Linux, the
web (WebAssembly) and bare metal. Leaving out the headers for macOS, FreeBSD, NetBSD and other processors would save
about 100 MB. That is done only if every test still passes, and it never removes a target Alankar uses.

**Pillars on demand.** When a program uses a pillar that isn't installed, `alankar build` and `alankar run` stop and
ask:

```
This program uses AI (networks), which isn't installed yet.
  LibTorch 2.12.1 (CPU), BSD-3-Clause, 128 MB to download, 485 MB installed
  SHA-256 7c3f... (pinned in Alankar)
Download it now? [y/N]
```

After the download, the program builds exactly as it does today. Where nothing can be asked (VS Code, tests,
`--no-input`), Alankar stops instead, with the command that installs the pillar.

Today's `alankar install ...` already pins sizes, licences and SHA-256s, so this is mostly asking at the right moment.

## 6. An offline bundle

Some pillars are bigger than GitHub allows for one file: LibTorch for NVIDIA cards on Windows is 3.8 GB, and the limit
is 2 GB. A single bundle download would also re-host other people's large files. So instead:
- `alankar bundle E:\alankar-offline` on a computer with internet downloads the core and every pillar, all pinned and
  checked, into a folder or USB drive. That is about 6 GB with the NVIDIA build of LibTorch, about 2.5 GB without.
- `alankar install --from E:\alankar-offline` on the offline computer installs from it, checking every SHA-256 again.

## 7. Add-on packs, and `alankar update`

**A pack** is a folder, or a `.alkpack` zip, holding:
- `pack.toml`: its name, version, the Alankar versions it works with, and its files with size, SHA-256 and licence;
- its sentences (a `.patterns` file);
- the Python that reads, checks and translates them;
- its libraries, prebuilt per system;
- its tests, which `alankar doctor` runs.

The core loads installed packs at start-up, through one extension point in the reader, checker and translator. That
is the same shape the pillars have now, so the existing pillars become the first packs.

**Packs are signed.** A pack holds code, so it is signed with minisign, which Alankar already verifies for libsodium.
The core carries the public key, and an unsigned pack isn't loaded unless the person asks for it by name.

**`alankar update`:**
- reads a signed list of versions from the repository's GitHub Releases;
- shows what changed, the size and the licences;
- downloads and checks the update, then switches to it, keeping the old version until the new one passes `doctor`.

## 8. Proving it on a clean computer

**Windows Sandbox can't be used here.** It needs Windows 11 Pro, and this computer has Windows 11 **Home**. The
options are in the questions below.

**Linux:** a new WSL distribution (`wsl --install Ubuntu-24.04 --name alankar-clean`). That is about 350 MB, needs
no admin rights, and has nothing installed: no Python, no compiler, no Git. It is deleted afterwards.

**What is run there, from the installer and nothing else:**
- **Both full suites.** The test tools (pytest) are added beside Alankar, never into it. A few tests call
  Microsoft's or clang's tools directly: the C++ speed baselines, one C-functions test, two design tests and one
  games test. On the clean computer those run against prebuilt copies.
- **`alankar parity`** and **the differential tests** (their Python twins run in the test tools' Python, not
  Alankar's).
- **`alankar bench`, all pillars.**

**The speed rule.**
- The 3% is measured on this PC. Today's Alankar and the new one run the same benchmarks in the same session, 30 runs
  each, against the same prebuilt Microsoft C++ and clang programs. Speeds inside a virtual machine aren't comparable
  with today's numbers.
- On the clean machines the benchmarks are run to prove they work and agree with each other.

**Passing:**
- every test that passes today passes;
- no benchmark is more than 3% slower;
- programs built on the clean computer run on another clean one.

## Time

| Part | Work |
| --- | --- |
| Windows linking with lld-link and MinGW-w64; bridges built by clang; `zig rc`; speed and tests checked | 8 to 12 days |
| Prebuilt bridges, OpenCASCADE and whisper.cpp; the release build on GitHub Actions | 8 to 12 days |
| The private Python on both systems, and beside Python-pillar programs | 4 to 6 days |
| Installers, pillars on demand, `bundle`, packs, `update`, `doctor` | 8 to 10 days |
| Clean-machine proof, the README's install section | 4 to 6 days |
| **Total** | **about 6 to 9 weeks** |

## Minimum computer

- **Windows:** Windows 10 or 11, 64-bit (x86-64).
- **Linux:** x86-64 with glibc 2.28 or newer. That is any mainstream distribution from 2019 on; it is
  llvmlite's oldest.
- **Memory:** 4 GB (the compiler uses about 300 to 500 MB while building).
- **Disk:** about 600 MB for the core, plus the pillars a person uses (AI on an NVIDIA card is about 4 to 6 GB).
- **Programs Alankar builds:** they run with nothing installed, on Windows 10 and 11, and on any x86-64 Linux from
  2012 on. Pillar programs get their files beside them, as today.

## Licences to check, file by file, before anything ships

| Part | Licence | Can be shipped |
| --- | --- | --- |
| Zig | MIT | yes |
| LLVM, in Zig and llvmlite | Apache-2.0 with LLVM exception; llvmlite BSD-2 | yes |
| MinGW-w64 runtime | ZPL-2.1, MIT-style and public domain parts | yes, to verify per file |
| musl | MIT | yes |
| Python (Windows embeddable) | PSF-2.0; inside: OpenSSL Apache-2.0, libffi MIT, SQLite public domain, zlib, bzip2, xz | yes; `vcruntime140.dll` is Microsoft's redistributable |
| python-build-standalone | its build: BSD-3; parts as above | to verify: readline (GPL) vs libedit |
| pygls, lsprotocol, cattrs, attrs | Apache-2.0, MIT, MIT, MIT | yes |
| Inno Setup (in the installer it makes) | Inno Setup licence (permissive) | yes |
| AppImage runtime | MIT | yes |
| OpenCASCADE, prebuilt | LGPL-2.1 with exception | yes, as a DLL, with its source offered |
| whisper.cpp, ggml | MIT | yes |
| Pillars downloaded from their makers (LibTorch, NVIDIA's, ONNX Runtime, FFmpeg LGPL build, raylib, ...) | as today, in `docs/*-licences.md` | unchanged: still downloaded from their makers, not re-hosted |

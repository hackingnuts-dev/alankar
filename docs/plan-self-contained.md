# Plan: Alankar that needs nothing else installed

**Status:** approved by the owner on 2026-12-06, with the decisions below. Nothing is built yet. It is next in
the queue ([docs/handoff.md](handoff.md)), after the batch with JSON reading and the licence.

**The goal.** A person downloads one file, runs it, and can build every kind of Alankar program. They don't need
Python, Git, Microsoft's C++ Build Tools or administrator rights.

**The hard rule.** Alankar stays exactly as capable as it is today:
- no feature is lost, and every pillar works the same;
- no benchmark gets more than 3% slower;
- programs built by the self-contained Alankar run on other computers with nothing installed, unless they use a
  pillar, which then downloads automatically (showing size, licence and pinned SHA-256, and asking first).

If Zig and MinGW-w64 can't fully replace Microsoft's tools for some part (a library that needs Microsoft's C++
format, or a speed loss), nothing is removed: that part ships prebuilt, so users still need nothing extra, and the
owner is told exactly which part and why. **Any trade-off that can't be avoided is brought to the owner before it
is made.**

**The proof.** Both full test suites, `alankar parity`, the differential tests and `alankar bench` against MSVC
and clang, run on a clean machine with nothing installed, compared with today's results: every test that passes
today still passes, and no benchmark is more than 3% slower.

## The owner's decisions (2026-12-06)

1. **Clean Windows machine:** Windows Sandbox if this edition has it. It doesn't: this PC runs Windows 11 Home,
   and Sandbox needs Pro. So: Microsoft's free Windows 11 evaluation in a virtual machine. **Linux:** a fresh WSL
   distribution.
2. **Signing:** ship **unsigned** for now. Before the first public release, check whether SignPath's free signing
   for open-source projects fits Alankar. If it doesn't, the owner sets up Microsoft Artifact Signing (the owner
   is in the US, so an individual account is possible). **Don't sign up for or buy anything:** give the exact cost
   first.
3. **Installs on this PC, for making releases only:** Inno Setup, and the Windows evaluation image (only because
   Sandbox isn't available). Approved. The virtual-machine software itself still needs an administrator prompt:
   stop and ask then.
4. **The C runtime:** accepted. Programs use the Universal C Runtime that is part of Windows 10 and 11. The README
   says Windows 10 or 11 is required.
5. **The speed method:** accepted. The 3% limit is measured on this PC, today's Alankar and the new one side by
   side, 30 runs each, against the same prebuilt C++ programs; the clean machines run every benchmark to prove
   they work.
6. **Order:** first the batch already started (Apache-2.0 LICENSE and NOTICE, four message fixes, JSON reading with
   the recipe and lesson), both suites, commit and push. Then this plan.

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
- **The signals bridge (`signals_bridge.c`),** the owner's decision of 2026-12-08. Zig's clang makes "the events
  in" 7 to 10% slower than Microsoft's compiler, and nothing tried won that back (see the handoff). So it is built
  at release time by Microsoft's compiler, as an object, not a DLL, which Zig's linker joins into the program, so a
  program is still one file.
  - It is compiled with `/Zl`, so it names no Microsoft runtime library; the program's runtime is Windows'
    `ucrtbase.dll`.
  - The headers' printf and scanf option functions are renamed in it. They share their names with MinGW-w64's but
    mean something else, and the linker keeps only one of each: naming sounds then couldn't find its model.
  - Its request for `uuid.lib` is blanked: the bridge's GUIDs are its own.
  - It ships in `alankar/bridges/prebuilt/`, named by a fingerprint of its source and settings, so a changed
    source never uses an old one. Where none matches and Microsoft's compiler isn't installed, Zig's clang builds it,
    with the same answers, a little slower (`build.microsofts_object`).
  - On Linux, Zig builds it, as before.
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
- Unsigned at first (decision 2). Before the first public release: SignPath's free open-source signing if it
  fits, otherwise Microsoft Artifact Signing, set up by the owner, with the exact cost given first.
- Inno Setup is installed on the computer that makes releases (approved). Users don't need it.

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

## 7. Add-on packs, and `alankar upgrade`

**A pack** is a folder, or a `.alkpack` zip, holding:
- `pack.toml`: its name, version, the Alankar versions it works with, and its files with size, SHA-256 and licence;
- its sentences (a `.patterns` file);
- the Python that reads, checks and translates them;
- its libraries, prebuilt per system;
- its tests, which `alankar doctor` runs.

The core loads installed packs at start-up, through one extension point in the reader, checker and translator. That
is the same shape the pillars have now, so the existing pillars become the first packs.

**Packs are signed.** A pack holds code, so it is signed with minisign. The core carries the public key, and an
unsigned pack isn't loaded unless the person asks for it by name.

**How signatures are checked (the owner's decision, 2026-12-08):**
- **With libsodium, no new dependency and no cryptography of Alankar's own.** `alankar/bridges/signatures` checks
  minisign's Ed25519 signatures with `crypto_sign_ed25519_verify_detached`, and minisign's prehashed ones ("ED",
  its default) with BLAKE2b-512 (`crypto_generichash_blake2b`). Python only reads the file format.
- libsodium is built by Zig, from the security pillar's pinned source, with `signatures.c` into one small library
  (`alankar_signatures.dll`, 352 KB; `libalankar_signatures.so`, for glibc 2.28). Each release carries it built,
  with libsodium's licence (ISC).
- **The tests use real minisign signatures** (`tests/data/signatures`, made by minisign 2.0.1 with test keys that
  were deleted): prehashed and legacy signatures pass, and a changed file, signature or trusted comment, another
  key, and minisign 2's SLH-DSA signatures are refused.
- **The key is Ed25519 (`minisign -G -E`).** minisign 2 makes SLH-DSA (post-quantum) keys by default, and libsodium
  has no SLH-DSA. minisign 2.0.1 is pinned in `alankar/toolchain/signing.toml` (ISC); it runs on the owner's
  computer only.
- **The owner makes the key, step by step, with Claude.** The owner chooses the password. The secret key stays
  outside the repository, with a backup on a USB drive. Only the public key goes in the repository.
- **No secret key is ever published.** `alankar/tools/secrets_check.py` refuses a repository or a release that
  holds one: minisign's secret keys of both kinds, PEM and OpenSSH private keys, and files named as keys. The
  release builder runs it on both; publishing will run it too.

**`alankar upgrade`** (updates Alankar itself, as Deno's and Bun's do; `alankar update hello.alk` stays: a program's
packages; and `alankar migrate` rewrites old programs to the new way):
- reads a signed list of versions from the repository's GitHub Releases;
- shows what changed, the size and the licences;
- downloads and checks the update, then switches to it, keeping the old version until the new one passes `doctor`.

**Built (2026-12-08):**
- **Packs** (`alankar/packs.py`, `alankar pack add|list|check|remove|trust|make|zip`):
  - A pack is a folder or a `.alkpack` zip: `pack.toml` (name, version, the Alankar versions it works with,
    description, licence, tests, and every file with its size, SHA-256 and licence) and `pack.toml.minisig`. As
    `pack.toml` holds every file's SHA-256, its signature covers them all. A file not listed is refused, and so is a
    path that leaves the pack.
  - Its sentences are taught in Alankar, in `NAME.alk`, which may use C functions from the pack's own libraries.
    Libraries prebuilt per system go in `systems/windows-x86_64/` and `systems/linux-x86_64/`; only this
    computer's are installed, beside `NAME.alk`. Its tests are `.alk` files with `test that` sentences.
  - **The one extension point** is the package resolver (`packages.package_folders`): installed packs
    (`~/.alankar/packs/NAME/VERSION`) are found after a program's own `packages` folders, and used with the same
    sentence, `use the shapes package, version 1`, and the same lock file.
  - **Trust:** Alankar's own key (in the release), and keys the person trusts with `alankar pack trust`, which
    shows the key's number and asks. An unsigned pack is installed only with `--unsigned`, which is asking for it
    by name. A wrong signature is never installed.
  - **Each use checks again:** every time a program uses an installed pack, its signature and every file are
    checked. A pack changed, added to or unsigned after it was installed is refused, with a message that says how
    to fix it.
  - **`alankar doctor`** checks every installed pack and runs its tests. The tests are run from a copy, so nothing
    is written into the pack.
  - **Not yet:** packs that add to the compiler itself in Python (new kinds of sentence, with their checker and
    translator). The existing pillars becoming packs needs that. It comes when a pillar is first moved out.
    Nothing that works today is changed.
- **The installed layout,** so an upgrade can switch, and switch back:
  - `Alankar\alankar.cmd` (Linux `bin/alankar`) is on the PATH and runs `versions\<current>\`.
  - `current` names the version in use, and `previous` the one before.
  - The release folder is unchanged inside `versions\X.Y.Z`, and its own launcher still works alone.
  - The installer installs this way, and so does the Linux `.tar.xz` (`alankar/bin/alankar`, `alankar/current`,
    `alankar/versions/X.Y.Z`).
  - The installer also makes the Windows `.tar.xz` for upgrades.
  - The VS Code extension (0.4.1) follows `current`.
- **`alankar upgrade`** (`alankar/tools/upgrade.py`):
  1. It reads `versions.toml` and `versions.toml.minisig` from the release tagged `versions`, a fixed address for
     both channels, and refuses the list unless Alankar's own key signed it.
  2. It picks the newest version for this computer: stable, or with `--preview` the previews too. It shows what
     changed, the size and the licences, and asks; `--check` only says.
  3. It downloads, checking the size and the SHA-256 from the signed list, and unpacks into `versions/`.
  4. It runs the new version's own `alankar doctor --core` (its Python, its files, Zig, and a one-line program
     built and run). Only if that passes does `current` change.
  5. The previous version stays (`alankar upgrade --back`), and older ones are removed.

  From Alankar's source it says to use git. `python -m alankar.tools.release versions-add` writes a version's
  entry, which the owner then signs.

## 8. Proving it on a clean computer

**Windows:** Windows Sandbox can't be used here: it needs Windows 11 Pro, and this computer has Windows 11
**Home**. So (decision 1): a virtual machine with Microsoft's free 90-day Windows 11 evaluation (about 6 GB),
with nothing installed but Alankar's installer. Installing the virtual-machine software needs an administrator
prompt: stop and ask the owner to do that step.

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

# Known limits of Alankar 0.1

Alankar 0.1 is its first public release (0.1.0, then 0.1.1, 0.1.2, 0.1.3, 0.1.4 and 0.1.5). This page lists what it can't do yet, and what to expect. Each limit
that is being worked on says where in [the roadmap](../plan-roadmap-2027.md).

## Computers

- **Alankar runs on 64-bit Windows 10 and 11, and 64-bit Linux, on x86-64 processors.** It doesn't run on macOS,
  or on ARM computers (such as Apple M-series or Snapdragon laptops).
- **Linux:** programs with windows, sound, speech, printing or maps use Linux's own desktop libraries. A computer
  without them (a server, or a minimal install) builds the program, then names the missing library, its Ubuntu
  package and the command that installs it. It asks first, and never installs anything by itself.
- **Linux needs glibc 2.28 or newer** (Ubuntu 18.10 and later, Debian 10 and later, RHEL 8 and later). The AI
  pillar's LibTorch parts need glibc 2.32 or newer (Ubuntu 20.10 and later, Debian 11 and later, RHEL 9 and later).
- **The first build is slow.** It takes about half a minute and peaks at about 1.2 GB of memory, while Zig makes
  its C runtime once. Later builds take about a second and use under 100 MB (measured on 2026-12-09 with the 0.1
  Windows release: 26 s and 1,221 MB, then 1 s and 35 MB).

## Installing and upgrading

- **The Windows installer isn't signed with a code-signing certificate yet,** so Windows SmartScreen may warn
  that it doesn't know the publisher. The installer's SHA-256 checksum and its minisign signature (with the
  project's public key) are given on the release page. Signing through SignPath is planned after this release.
- **Uninstalling leaves `.alankar` in your user folder:** Alankar's cache and any pillars it downloaded. Delete it
  by hand if you want the space back.
- **`alankar upgrade` is new in 0.1.** It is first used for real when 0.2 comes out.
- **Big pillars are downloaded when a program first needs them,** not with the installer. Alankar says each
  one's size and licence, and asks first. LibTorch for AI is the largest: 3.8 GB to download on Windows; on Linux, 128 MB for the
  processor, or about 2.5 GB with an NVIDIA card.
  `alankar bundle` puts every pillar on a USB drive, for a computer with no internet.
- **Python inside Alankar:** 3.14.11 on Windows, and 3.14.10 on Linux, until python-build-standalone publishes
  3.14.11. Alankar's Python is private to it and isn't put on the PATH.
- **The Linux downloads of 0.1.0 to 0.1.3 contain unused helper scripts with a build-machine path.** A few
  scripts that pip writes into `python/bin` (`python-zig` in 0.1.0; also `mcp`, `uvicorn`, `jsonschema`, `idna`,
  `httpx2` and `cffi-gen-src` from 0.1.1) begin with the path of the folder the release was built in. Alankar never
  runs them, so nothing is affected, but they can't start on your computer. Fixed in 0.1.4: please upgrade
  (`alankar upgrade`).

## The language and its pillars

- **Boards (Arduino, ESP32, Raspberry Pi Pico)** use only part of Alankar: numbers, text, maths, decisions,
  loops, taught sentences, waiting, and the pins. ESP32 programs are compiled through arduino-cli. Alankar
  compiled straight to the chip is step 2 of the roadmap.
- **AI on the graphics card needs an NVIDIA card.** Without one, networks run on the processor, more slowly.
- **On Windows, a computer without an NVIDIA card gets LibTorch built for the processor** (since 0.1.3: 202 MB,
  instead of 3.8 GB for the NVIDIA build). A computer that gets an NVIDIA card later needs `alankar install ai`
  again for the NVIDIA build; with both installed, the NVIDIA one is used.
- **Alankar Studio is for Windows only** (0.1.5). On Linux, write programs in any editor and use `alankar run`.
  Studio for Linux comes next.
- **Ask AI in Studio** needs your own Claude or OpenRouter key (you pay the provider), or a model running on your
  own computer through Ollama or LM Studio. The cost Studio shows comes from a dated price list, so it is rough.
  A small model on your own computer is slow (one to several minutes a request on a laptop) and its programs may
  still have mistakes: Alankar's checker finds them, and nothing runs until you press Run. **Fix with AI** with a
  small model on your computer (tried with DeepSeek-R1-0528-Qwen3-8B in LM Studio) mends a few mistakes in a
  longer program, but may need several tries, and may not manage a program with many: a try that isn't better is
  dropped, and if none is, the program is left as it was. A game is test-run hidden for 10 seconds of game
  time, so a problem that only shows up later isn't caught.
- **Pictures and videos in Ask AI and Fix with AI** go only to a model that can see pictures: any Claude model,
  the OpenRouter models Studio knows can (its list is dated), or a vision model in LM Studio or Ollama, which say
  themselves. A video is up to 30 seconds and becomes at most four frames (at most 8 pictures a request); what
  happens between them isn't seen. MP4 needs Windows' Media Foundation, which "N" editions of Windows lack unless
  the Media Feature Pack is installed; a GIF works everywhere. The cost of a picture is Claude's rule (its width
  times its height over 750 tokens), so for other models it is rough.
- **Studio's debugger** pauses only on the lines of the program open in the tab, not in another file it uses,
  and shows up to 256 names (each value on one line: a new line in a text shows as ↵). A breakpoint moves with
  its line when whole lines are put in or taken out; a line split in two may take it to either part.
  Each step is a line: a line that uses a taught sentence goes through that sentence's lines too, one at a time.
- **The AI connector (`alankar mcp`)** has been tried with Claude Code and Claude Desktop. VS Code and Codex
  follow the same standard, but haven't been tried yet. An assistant that can't ask you before a run (MCP elicitation)
  can't run programs, unless you allow runs in the sandbox for it (`--allow-run`). A program with a window hasn't been
  tried in the sandbox yet. On Linux, the sandbox needs Linux 5.13 or newer (6.7 or newer to also block the
  network).
- **Healthcare is for learning only.** It isn't a medical device, and mustn't be used to diagnose or treat
  anyone.
- **Packs:** a pack teaches its sentences in Alankar, and may bring its own C libraries. Packs can't yet add new
  kinds of sentence to the compiler itself. No packs are published yet.
- **The VS Code extension** comes as a `.vsix` file with the release. It isn't on the Marketplace yet.

## Reporting a problem

Use the [bug form](https://github.com/hackingnuts-dev/alankar/issues/new/choose), with what `alankar --version`
and `alankar doctor` say.

# Known limits of Alankar 0.1

Alankar 0.1 is its first public release. This page lists what it can't do yet, and what to expect. Each limit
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

## The language and its pillars

- **Boards (Arduino, ESP32, Raspberry Pi Pico)** use only part of Alankar: numbers, text, maths, decisions,
  loops, taught sentences, waiting, and the pins. ESP32 programs are compiled through arduino-cli. Alankar
  compiled straight to the chip is step 2 of the roadmap.
- **AI on the graphics card needs an NVIDIA card.** Without one, networks run on the processor, more slowly.
- **`alankar doctor` may name LibTorch "with CUDA" on a computer without an NVIDIA card.** On Windows, Alankar 0.1
  uses LibTorch's CUDA build on every computer, so `alankar install ai` downloads it (3.8 GB) there too, and
  networks run on the processor. Fixed in 0.1.1.
- **Healthcare is for learning only.** It isn't a medical device, and mustn't be used to diagnose or treat
  anyone.
- **Packs:** a pack teaches its sentences in Alankar, and may bring its own C libraries. Packs can't yet add new
  kinds of sentence to the compiler itself. No packs are published yet.
- **The VS Code extension** comes as a `.vsix` file with the release. It isn't on the Marketplace yet.

## Reporting a problem

Use the [bug form](https://github.com/hackingnuts-dev/alankar/issues/new/choose), with what `alankar --version`
and `alankar doctor` say.

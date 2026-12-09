# Changelog (DRAFT: not published; finish it with the measured sizes, then show the owner)

All notable changes to Alankar. Versions follow semantic versioning: from 0.1 on, existing programs keep working,
and anything being replaced gives a deprecation warning for at least one release first.

## 0.1.0 (date: when published)

The first public release.

### One download, nothing else installed

- **Windows:** an installer for Windows 10 and 11 (x86-64). It installs for you alone, with no administrator
  rights, and puts `alankar` on your PATH. Download TO MEASURE, installed TO MEASURE.
- **Linux:** a `.tar.xz` for 64-bit Linux (glibc 2.28 or newer). Unpack it and run `alankar/bin/alankar`.
  Download TO MEASURE, unpacked TO MEASURE.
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

TO FILL: both full suites at the release's commit (Windows, then Linux), with the date, the commit, and the
passed, failed and skipped counts.

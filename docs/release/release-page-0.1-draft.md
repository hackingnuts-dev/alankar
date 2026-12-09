# Alankar 0.1.0: release page (DRAFT: not published)

**Not published. Shown to the owner on 2026-12-09; nothing is published until the owner says OK.**

Before publishing, still to do:
- The owner signs the four files with the project's key (`minisign -Sm FILE`; the secret key is only theirs) and
  makes `SHA256SUMS` from the values below.
- The release is tagged at 1c66771, the commit the files were built from and both full suites passed on.
- The clean-machine test (VirtualBox) hasn't run: the owner chooses whether to run it before publishing.

---

## Alankar 0.1.0

The first public release of Alankar, a programming language you write in plain English sentences. It builds
real, fast programs for Windows and Linux. [What is Alankar?](../what-is-alankar.md)

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.0-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 118.2 MB | `df6aa41e79fb1f2c81841541c8f99fdc5d476c398924e3d0c2e401a8863ec638` |
| `alankar-0.1.0-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 122.8 MB | `e3a5ab18dc292173c06a6c406e64a3b9c6e1979a457be1bb58a6b7622e4b925c` |
| `alankar-0.1.0-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 119.0 MB | `0356d9d7a5fa7e43d7369d7a296148d546c797d0ddb766521fe953a55666ad1f` |
| `alankar-0.4.1.vsix` | the VS Code extension | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

**Check a download:** `minisign -Vm alankar-0.1.0-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`
(key number 3158CAE1E2DD2F8B, also in the repository: `alankar/toolchain/alankar-signing.pub`).

### Install

- **Windows:** run the installer, then open a new terminal and run `alankar doctor`. Windows SmartScreen may warn
  about an unknown publisher: the installer isn't code-signed yet ([known limits](known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.0-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

Then try the demos: `alankar demos`.

### What's in it

The [changelog](CHANGELOG-draft.md):
- one download, with nothing else installed;
- pillars on demand, and an offline bundle;
- signed packs, and `alankar upgrade`;
- five demos;
- the VS Code extension 0.4.1.

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Disk:** about 660 MB installed on Windows, and 690 MB on Linux. A pillar downloaded later adds its own size,
  which Alankar says before it asks.
- **Memory:** the first build peaks at about 1.2 GB, for about half a minute, while Zig makes its C runtime once.
  Later builds use under 100 MB.
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor.

### Known limits

[Known limits of 0.1](known-limits.md). In short:
- x86-64 Windows and Linux only;
- the installer isn't code-signed yet;
- boards use part of the language;
- AI on the graphics card needs NVIDIA.

### Tested

At commit 1c66771, the one the files are built from, on 2026-12-09:
- **Windows:** the full suite passed: 2413 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite passed: 2356 passed, 0 failed, 115 skipped.
- **Each package, unpacked into a fresh folder:** `alankar --version` (0.1.0) and `alankar doctor --core` passed,
  and a program was built and run.
- **The demos runner, with the Windows release's own launcher:** 5 ran, 0 failed.
  - AI on an RTX 5090: 96.8% right, trained in 3.2 s.
  - Primes: Alankar 0.115 s against C++ 0.114 s.
- **Not yet run:** the installer on a clean Windows computer (the VirtualBox test).

### Reporting problems

[A bug or an idea](https://github.com/hackingnuts-dev/alankar/issues/new/choose).

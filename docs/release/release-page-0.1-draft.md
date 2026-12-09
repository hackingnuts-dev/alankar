# Alankar 0.1.0: release page (DRAFT: not published)

**Not published. Show this to the owner, and publish nothing until the owner says OK.** Every "TO MEASURE" is
filled in from the rebuilt releases before it is shown.

---

## Alankar 0.1.0

The first public release of Alankar, a programming language you write in plain English sentences. It builds
real, fast programs for Windows and Linux. [What is Alankar?](../what-is-alankar.md)

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.0-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | TO MEASURE | TO MEASURE |
| `alankar-0.1.0-linux-x64.tar.xz` | 64-bit Linux | TO MEASURE | TO MEASURE |
| `alankar-0.1.0-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | TO MEASURE | TO MEASURE |
| `alankar-0.4.1.vsix` | the VS Code extension | TO MEASURE | TO MEASURE |
| `SHA256SUMS` and `*.minisig` | checksums, and signatures with the project's key | | |

**Check a download:** `minisign -Vm alankar-0.1.0-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`
(key number 3158CAE1E2DD2F8B, also in the repository: `alankar/toolchain/alankar-signing.pub`).

### Install

- **Windows:** run the installer, then open a new terminal and run `alankar doctor`. Windows SmartScreen may warn
  about an unknown publisher: the installer isn't code-signed yet ([known limits](known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.0-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.

Then try the demos: `alankar demos`.

### What's in it

The [changelog](CHANGELOG-draft.md): one download with nothing else installed, pillars on demand, an offline
bundle, signed packs, `alankar upgrade`, five demos, and the VS Code extension 0.4.1.

### Minimum computer

TO MEASURE again on the rebuilt release (last measured: the first build peaks at 1.3 GB of memory, later builds
under 200 MB; about 700 MB of disk).

### Known limits

[Known limits of 0.1](known-limits.md). In short: x86-64 Windows and Linux only; the installer isn't code-signed
yet; boards use part of the language; AI on the graphics card needs NVIDIA.

### Tested

TO FILL: both full suites at the release's commit, and the clean-machine test (if it has run by then; otherwise
say it hasn't).

### Reporting problems

[A bug or an idea](https://github.com/hackingnuts-dev/alankar/issues/new/choose).

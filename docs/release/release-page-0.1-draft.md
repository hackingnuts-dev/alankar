## Alankar 0.1.0

The first public release of Alankar, a programming language you write in plain English sentences. It builds
real, fast programs for Windows and Linux.
[What is Alankar?](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/docs/what-is-alankar.md)

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.0-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 118.2 MB | `f1dab12b3ca1f8a6b1cececfd76906bc1b47e6e72a4f6f1d53ebfe424c4dc8d8` |
| `alankar-0.1.0-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 122.8 MB | `adbfd50f3c1962f50921ff1fb68aebc8b52c2f3625ed78de6b134665727734da` |
| `alankar-0.1.0-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 119.0 MB | `7689272e3b0872f4ffdc5085204ec12b13168147f19e0c536479db485bf96dcc` |
| `alankar-0.4.1.vsix` | the VS Code extension | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

### Check your download

**The quick check (the checksum):**
- **Windows, in PowerShell:** `Get-FileHash alankar-0.1.0-windows-x64.exe -Algorithm SHA256`. The hash it shows
  must match the one in the table above (upper or lower case doesn't matter).
- **Linux, in the folder with the download and `SHA256SUMS`:** `sha256sum -c SHA256SUMS --ignore-missing`. It
  must say `OK` for your file.

**The stronger check (the signature):** a checksum shows the file arrived whole; a signature also shows it came
from the project. With [minisign](https://jedisct1.github.io/minisign/), and the `.minisig` file next to the
download:

`minisign -Vm alankar-0.1.0-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`

The key number is 3158CAE1E2DD2F8B. The key is also in the repository:
[`alankar/toolchain/alankar-signing.pub`](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/alankar/toolchain/alankar-signing.pub).

### Install

- **Windows:** run the installer, then open a new terminal and run `alankar doctor`. It should end with "Everything
  Alankar needs is here", and list the pillars that aren't installed yet: each downloads the first time a program
  needs it, and asks first. Windows SmartScreen may warn about an unknown publisher: the installer isn't
  code-signed yet
  ([known limits](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/docs/release/known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.0-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

Then try the demos: `alankar demos`.

### What's in it

The [changelog](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/docs/release/CHANGELOG.md):
- one download, with nothing else installed;
- pillars on demand, and an offline bundle;
- signed packs, and `alankar upgrade`;
- five demos;
- the VS Code extension 0.4.1.

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Memory:** 4 GB. The first build peaks at about 1.2 GB, for about half a minute, while Zig makes its C runtime
  once. Later builds use under 100 MB.
- **Disk:** about 640 MB installed on Windows, and 690 MB on Linux. A pillar downloaded later adds its own size,
  which Alankar says before it asks.
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor.

### Known limits

[Known limits of 0.1](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/docs/release/known-limits.md). In
short:
- x86-64 Windows and Linux only;
- the installer isn't code-signed yet;
- boards use part of the language;
- AI on the graphics card needs NVIDIA.

### Tested

At commit d630eca, the one the files are built from, on 2026-12-09:
- **Windows:** the full suite passed: 2416 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite passed: 2359 passed, 0 failed, 115 skipped.
- **Each package, unpacked into a fresh folder:** `alankar --version` (0.1.0) and `alankar doctor --core` passed,
  and a program was built and run.
- **The demos runner, with the Windows release's own launcher:** 5 ran, 0 failed.
  - AI on an RTX 5090: 96.8% right, trained in 2.6 s.
  - Primes: Alankar 0.115 s against C++ 0.114 s.
- **On a clean Windows 11 Home** (a fresh, unactivated install in VirtualBox, with a local account and nothing else
  installed), the real installer:
  - installed in 83 s, without administrator rights, and put Alankar on the PATH;
  - `alankar --version` said 0.1.0;
  - `alankar doctor` said "Everything Alankar needs is here", with 13 parts of pillars not installed yet;
  - a program built in 5 s and ran;
  - the demos: 4 ran, 0 failed, and AI was skipped until its pillar is installed;
  - the uninstaller removed the program, its PATH entry and its uninstall entry. It leaves `.alankar` in your user
    folder (Alankar's cache and downloaded pillars), to delete by hand if you want.

### Licence

Alankar is under the
[Apache License 2.0](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/LICENSE). The other people's software
it carries keeps its own licence: see
[THIRD_PARTY_NOTICES.md](https://github.com/hackingnuts-dev/alankar/blob/v0.1.0/THIRD_PARTY_NOTICES.md).

### Privacy

Alankar collects no data and sends none: no telemetry, no usage statistics, no automatic update checks. It goes
online only when you ask it to:
- to download a pillar or an upgrade (from where each is published, after asking);
- for `alankar write`, and programs that "ask the AI", which send their words to OpenRouter (openrouter.ai) with
  your own key (`OPENROUTER_API_KEY`). `alankar write` sends your description, Alankar's rules for writing
  programs, and the compiler's mistakes for the AI to fix.

### Reporting problems

[A bug or an idea](https://github.com/hackingnuts-dev/alankar/issues/new/choose).

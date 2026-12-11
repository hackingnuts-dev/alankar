## Alankar 0.1.1

Alankar Studio, Ask AI, and a connector for AI assistants, on top of Alankar 0.1.0. Alankar is a programming
language you write in plain English sentences; it builds real, fast programs for Windows and Linux.
Already on 0.1.0? Run `alankar upgrade`.

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.1-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 131.4 MB | `7dd016786655d2b4164b24de5c7e1b593e94c969832b80c9da816f85a26ad341` |
| `alankar-0.1.1-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 129.6 MB | `14b7bb13c6e8314f3c26bc083b4412055b700e12a59645d4ae49a1da38c81e27` |
| `alankar-0.1.1-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 130.4 MB | `056e078946350fd8201940845c17319bdf4f13b3d9df007845ef5fd40f4a02ad` |
| `alankar-0.4.1.vsix` | the VS Code extension (unchanged since 0.1.0) | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

### Check your download

**The quick check (the checksum):**
- **Windows, in PowerShell:** `Get-FileHash alankar-0.1.1-windows-x64.exe -Algorithm SHA256`. The hash it shows
  must match the one in the table above (upper or lower case doesn't matter).
- **Linux, in the folder with the download and `SHA256SUMS`:** `sha256sum -c SHA256SUMS --ignore-missing`. It
  must say `OK` for your file.

**The stronger check (the signature):** with [minisign](https://jedisct1.github.io/minisign/), and the `.minisig`
file next to the download:

`minisign -Vm alankar-0.1.1-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`

The key number is 3158CAE1E2DD2F8B, the same key as 0.1.0's. It is also in the repository:
[`alankar/toolchain/alankar-signing.pub`](https://github.com/hackingnuts-dev/alankar/blob/v0.1.1/alankar/toolchain/alankar-signing.pub).

### Install

- **Windows:** run the installer. Open **Alankar Studio** from the Start menu, or open a new terminal and run
  `alankar doctor`, which should end with "Everything Alankar needs is here". Windows SmartScreen may warn about an
  unknown publisher: the installer isn't code-signed yet
  ([known limits](https://github.com/hackingnuts-dev/alankar/blob/v0.1.1/docs/release/known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.1-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **From 0.1.0:** `alankar upgrade`. It shows what changed, the size and the licences, and asks first;
  `alankar upgrade --back` returns to 0.1.0.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

### What's new

The [changelog](https://github.com/hackingnuts-dev/alankar/blob/v0.1.1/docs/release/CHANGELOG.md):
- **Alankar Studio (Windows):** write a program and press Run (F5), with no terminal. What it shows appears below,
  a mistake's line is marked in red with a plain-English explanation, and Examples has the five demos. It works
  offline.
- **Ask AI in Studio:** off until you turn it on. Describe a program in plain English, and an AI writes it into
  the editor: Claude or OpenRouter with your own key (kept only in Windows Credential Manager), or a free model on
  your own computer through Ollama or LM Studio, which gets a short guide to Alankar. Studio shows the model and a
  rough cost before anything is sent, Alankar's checker asks the AI to fix its mistakes, and nothing runs until you
  press Run.
- **The AI connector, `alankar mcp`:** Claude Code, Claude Desktop, Codex and VS Code can write, check, build, run
  and package Alankar programs on your computer, in one folder; programs run only in a sandbox, and only after you
  say yes. `alankar new my-app` makes a project ready for them.
  [How to connect each assistant](https://github.com/hackingnuts-dev/alankar/blob/v0.1.1/docs/ai-assistants.md).
- **The Alankar logo**, and Start-menu shortcuts for Alankar and Alankar Studio.
- **Friendlier `alankar upgrade` messages**, and `alankar run` starts at once the second time.
- **Fixed:** on a new Windows computer, `alankar upgrade`, pillar downloads and Ask AI could fail with
  "CERTIFICATE_VERIFY_FAILED"; they now check certificates the way Windows does.
- **`alankar doctor`** says plainly, on a computer without an NVIDIA card, that AI uses LibTorch's NVIDIA build for
  now. A version for any computer comes in 0.1.2.

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Memory:** 4 GB.
- **Disk:** about 700 MB installed on Windows, and 710 MB on Linux. A pillar downloaded later adds its own size,
  which Alankar says before it asks.
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor.
- **Ask AI:** your own Claude or OpenRouter key (you pay the provider), or Ollama or LM Studio with a model on your
  computer.

### Known limits

[Known limits of 0.1](https://github.com/hackingnuts-dev/alankar/blob/master/docs/release/known-limits.md). In
short: x86-64 Windows and Linux only; Studio is for Windows only; the installer isn't code-signed yet; the
connector has been tried with Claude Code and Claude Desktop (VS Code and Codex not yet); AI on the graphics card
needs NVIDIA.

### Tested

At commit 234b26e, the one the files are built from, on 2026-12-11:
- **Windows:** the full suite passed: 2539 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite passed: 2467 passed, 0 failed, 130 skipped.
- **A clean Windows 11 virtual machine:** installed with no administrator rights; `alankar doctor` passed; a
  program built and ran; the demos ran (4, and AI skipped); Alankar Studio ran a program from the Start menu; Ask
  AI was off until turned on and showed the cost before sending; `alankar mcp` from the installed copy passed all
  11 steps; `alankar upgrade --check` read the list of versions; uninstalling left only Alankar's cache folder.
- **Each package, unpacked into a fresh folder:** 0.1.1, `alankar doctor --core` passed, a program was built and
  run, and `alankar mcp` passed all 11 steps. The demos with the Windows package: 5 ran, 0 failed.
- **Speed:** within 3% of 0.1.0 on six core tasks (the fastest of 10 runs each), with the same output.

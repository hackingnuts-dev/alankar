## Alankar 0.1.3

A debugger in Alankar Studio for beginners, the AI's changes shown before they go in, and pictures and short videos
in Ask AI and Fix with AI, on top of Alankar 0.1.2. Alankar is a programming language you write in plain English
sentences; it builds real, fast programs for Windows and Linux. Already on 0.1.0, 0.1.1 or 0.1.2? Run
`alankar upgrade`.

> **If you use AI features on Windows, please upgrade.** In 0.1.0, 0.1.1 and 0.1.2, the AI features (`alankar
> install ai`, and programs that make or run networks) didn't work on a fresh Windows computer: one without
> Microsoft's C++ runtime, which many computers get from other programs but a new Windows doesn't have. It stopped
> with "MSVCP140.dll was not found". 0.1.3 fixes it: Alankar now brings that runtime itself. Everything else in
> those versions works as before.

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.3-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 131.5 MB | `2c5bb08d8d3ef8080a44f0650263d7b03fe5a1651dbcbe3e03fed82902eccfc3` |
| `alankar-0.1.3-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 129.6 MB | `36b103a6b89d02851f2a7c8008d990eaf9379fbfab113dd53be54b7447b75acd` |
| `alankar-0.1.3-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 130.5 MB | `5ab91a9d2af79746748f473901582156ea283603c4236cc6fc703702ada1fb17` |
| `alankar-0.4.1.vsix` | the VS Code extension (unchanged since 0.1.0) | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

### Check your download

**The quick check (the checksum):**
- **Windows, in PowerShell:** `Get-FileHash alankar-0.1.3-windows-x64.exe -Algorithm SHA256`. The hash it shows
  must match the one in the table above (upper or lower case doesn't matter).
- **Linux, in the folder with the download and `SHA256SUMS`:** `sha256sum -c SHA256SUMS --ignore-missing`. It
  must say `OK` for your file.

**The stronger check (the signature):** with [minisign](https://jedisct1.github.io/minisign/), and the `.minisig`
file next to the download:

`minisign -Vm alankar-0.1.3-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`

The key number is 3158CAE1E2DD2F8B, the same key as every release before. It is also in the repository:
[`alankar/toolchain/alankar-signing.pub`](https://github.com/hackingnuts-dev/alankar/blob/v0.1.3/alankar/toolchain/alankar-signing.pub).

### Install

- **Windows:** run the installer. Open **Alankar Studio** from the Start menu, or open a new terminal and run
  `alankar doctor`, which should end with "Everything Alankar needs is here". Windows SmartScreen may warn about an
  unknown publisher: the installer isn't code-signed yet
  ([known limits](https://github.com/hackingnuts-dev/alankar/blob/v0.1.3/docs/release/known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.3-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **From 0.1.0, 0.1.1 or 0.1.2:** `alankar upgrade`. It shows what changed, the size and the licences, and asks
  first; `alankar upgrade --back` returns to the version before.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

### What's new

The [changelog](https://github.com/hackingnuts-dev/alankar/blob/v0.1.3/docs/release/CHANGELOG.md):
- **A debugger in Studio, for beginners.** Click a line number (or F9) for a breakpoint, then Debug (Ctrl+F5). The
  line it is paused before is yellow, and the Debug panel says in plain English what that line does and lists
  every name with its value, a value that just changed in green with what it was. Step (F10), Continue (F5) and
  Stop (Shift+F5). A mistake that stops the program offers Fix with AI.
- **The AI's changes are shown before they go in.** What Ask AI or Fix with AI sends back opens first as a diff:
  red for a line taken out, green for one put in. Apply all, Apply selected or Reject, so the AI can't slip in a
  change you didn't ask for; and it is told to change only what was asked.
- **Pictures and short videos in Ask AI and Fix with AI:** paste a screenshot, drop a file, or add one; a video's
  key frames are picked for you. Each shows as a preview with a ✕, and nothing is sent until you press Send. A
  model that can't see pictures is named, with ones that can (Claude, OpenRouter's vision models, or a free one on
  your computer such as Qwen3-VL-8B).
- **A ✕ on every Studio tab**, and Close other tabs.
- **LibTorch for the processor on Windows:** without an NVIDIA graphics card, `alankar install ai` gets a 202 MB
  download instead of 3.81 GB. Networks work the same, just more slowly.
- **Friendlier messages:** a game on a computer without OpenGL 3.3 says what is missing and what to do, and
  `alankar doctor` names the OpenGL the computer has; a website whose port is taken names the program using it and
  a port that is free.
- **Fixed: AI on a fresh Windows computer** (see the note at the top): LibTorch, and every program using a network,
  now gets Microsoft's C++ runtime from Alankar.
- **Fixed:** a rare failure when several virtual machines were started at once for bare-metal programs.

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Memory:** 4 GB.
- **Disk:** about 700 MB installed on Windows, and 710 MB on Linux. A pillar downloaded later adds its own size,
  which Alankar says before it asks.
- **Games:** a graphics card with OpenGL 3.3 (almost every computer from the last ten years). Without it, a game
  says so and what to do.
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor, with a smaller download.
- **Ask AI and Fix with AI:** your own Claude or OpenRouter key (you pay the provider), or Ollama or LM Studio with
  a model on your computer. Pictures need a model that can see them.

### Known limits

[Known limits of 0.1](https://github.com/hackingnuts-dev/alankar/blob/v0.1.3/docs/release/known-limits.md). In
short: x86-64 Windows and Linux only; Studio is for Windows only; the installer isn't code-signed yet; Studio's
debugger pauses only in the program open in the tab, not in another file it uses; AI on the graphics card needs
NVIDIA.

### Tested

The files are built from commit 8d00d4b.
- **Windows:** the full suite: 2705 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite: 2592 passed, 0 failed, 171 skipped.
- **A clean Windows 11 virtual machine:** installed with no administrator rights; `alankar doctor`; the demos;
  `alankar install ai` chose the processor build (the machine has no NVIDIA card) and a network ran; Studio's
  debugger, the review of the AI's changes, a picture in Fix with AI, the tab ✕, and a game's no-OpenGL message
  (with the virtual machine's 3D acceleration off); then uninstalled.
- **Each package, unpacked into a fresh folder:** `alankar --version`, `alankar doctor --core`, a program built and
  run; the demos with the Windows package: 5 ran, 0 failed.
- **Speed:** against 0.1.2 on the six core tasks, the fastest of 10 runs each: every task within 3% or faster,
  except read_write_files at +3.5%, which, timed again over 30 runs, was 2.3% faster; every output the same.

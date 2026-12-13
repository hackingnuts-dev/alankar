## Alankar 0.1.2

Tabs in Alankar Studio, Fix with AI, and built-in sounds and pictures for games, on top of Alankar 0.1.1. Alankar
is a programming language you write in plain English sentences; it builds real, fast programs for Windows and
Linux. Already on 0.1.0 or 0.1.1? Run `alankar upgrade`.

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.2-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 131.4 MB | `0881d4b7213088d6d5054ef69437005b467eefdfda0427de37233f69dfc52027` |
| `alankar-0.1.2-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 129.6 MB | `e4679a9a7b8ed2cadda662a14844db2b5dd3e9ab205c20235edb096eeebd529e` |
| `alankar-0.1.2-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 130.5 MB | `1babf59735183e991409edf920db6a28512b131df57398a3b182fc692facc879` |
| `alankar-0.4.1.vsix` | the VS Code extension (unchanged since 0.1.0) | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

### Check your download

**The quick check (the checksum):**
- **Windows, in PowerShell:** `Get-FileHash alankar-0.1.2-windows-x64.exe -Algorithm SHA256`. The hash it shows
  must match the one in the table above (upper or lower case doesn't matter).
- **Linux, in the folder with the download and `SHA256SUMS`:** `sha256sum -c SHA256SUMS --ignore-missing`. It
  must say `OK` for your file.

**The stronger check (the signature):** with [minisign](https://jedisct1.github.io/minisign/), and the `.minisig`
file next to the download:

`minisign -Vm alankar-0.1.2-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`

The key number is 3158CAE1E2DD2F8B, the same key as 0.1.0's and 0.1.1's. It is also in the repository:
[`alankar/toolchain/alankar-signing.pub`](https://github.com/hackingnuts-dev/alankar/blob/v0.1.2/alankar/toolchain/alankar-signing.pub).

### Install

- **Windows:** run the installer. Open **Alankar Studio** from the Start menu, or open a new terminal and run
  `alankar doctor`, which should end with "Everything Alankar needs is here". Windows SmartScreen may warn about an
  unknown publisher: the installer isn't code-signed yet
  ([known limits](https://github.com/hackingnuts-dev/alankar/blob/v0.1.2/docs/release/known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.2-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **From 0.1.0 or 0.1.1:** `alankar upgrade`. It shows what changed, the size and the licences, and asks first;
  `alankar upgrade --back` returns to the version before.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

### What's new

The [changelog](https://github.com/hackingnuts-dev/alankar/blob/v0.1.2/docs/release/CHANGELOG.md):
- **Tabs in Alankar Studio:** each program in its own tab, with its own output, Answer box and run, so one can run
  while you edit another (Ctrl+T, Ctrl+W, Ctrl+Tab). Studio reopens your tabs next time.
- **Fix with AI in Studio** (Ctrl+Shift+K): the AI fixes the program in the editor, whoever wrote it, until
  Alankar's checker finds no mistakes and it runs for 10 seconds without a problem (a game hidden). Those test
  runs are said before you press Send, with a box to untick. Alankar's own sure fixes come first; for a longer
  program, the AI is asked for just the broken lines; a try that isn't better is dropped. The fix isn't saved
  until you press Run, and Ctrl+Z undoes it. Tried for real with a free model on a laptop (DeepSeek-R1-0528-Qwen3-8B
  in LM Studio): it mended three mistakes in a 90-line game in three tries, changing just those lines.
- **The AI writes better games:** it is shown how Alankar games are written, with two worked games.
- **Built-in sounds and pictures for games**, made by Alankar and free to use in any program: 7 sounds and 9
  pictures, a background among them. A game with a missing sound or picture still runs, and says which;
  `alankar assets missing game.alk`, or Studio's Run > Create placeholders, makes them.
- **A question waits in Studio's Answer box**, highlighted, and a wrong answer is asked again with a friendly
  message.
- **Fixed:** the letter keys in games, and a game's output in the terminal with `alankar run`.
- **Coming in 0.1.3:** a beginner-friendly debugger in Studio, and LibTorch's processor build on Windows (a much
  smaller download for a computer without an NVIDIA card).

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Memory:** 4 GB.
- **Disk:** about 680 MB installed on Windows, and 750 MB on Linux. A pillar downloaded later adds its own size,
  which Alankar says before it asks.
- **Games:** a graphics card with OpenGL 3.3 (almost every computer from the last ten years).
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor.
- **Ask AI and Fix with AI:** your own Claude or OpenRouter key (you pay the provider), or Ollama or LM Studio with
  a model on your computer.

### Known limits

[Known limits of 0.1](https://github.com/hackingnuts-dev/alankar/blob/v0.1.2/docs/release/known-limits.md). In
short: x86-64 Windows and Linux only; Studio is for Windows only; the installer isn't code-signed yet; Fix with AI
with a small model on your computer may need several tries; AI on the graphics card needs NVIDIA.

### Tested

At commit e71766a, the one the files are built from, on 2026-12-12 and 13:
- **Windows:** the full suite passed: 2658 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite passed: 2565 passed, 0 failed, 151 skipped.
- **A clean Windows 11 virtual machine:** installed with no administrator rights; `alankar doctor` passed; a
  program built and ran; the demos ran (4, and AI skipped). In Alankar Studio: two programs in two tabs, each with
  its own output; a question waited in the Answer box, "abc" was asked again, and 4 answered it; the tabs came back
  when Studio was opened again. Fix with AI, with a stand-in for a model on the computer, said the cost and the
  test runs before anything was sent, fixed a misspelled line in one try, and left the file as it was until Run.
  `alankar assets` listed the 7 sounds and 9 pictures, `alankar assets missing` made the 11 a game needed, and the
  game was built and played with them. Uninstalling left only Alankar's own folder in the user's home (its
  downloads).
- **Each package, unpacked into a fresh folder:** 0.1.2, `alankar doctor --core` passed, a program was built and
  run; `alankar mcp` passed all 11 steps (Windows). The demos with the Windows package: 5 ran, 0 failed.
- **Speed:** within 3% of 0.1.1 on six core tasks (the fastest of 10 runs each; the slowest +2.1%), with the same
  output.

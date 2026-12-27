## Alankar 0.1.5

Game windows you can resize, maximize and make full screen, on top of Alankar 0.1.4. Alankar is a programming
language you write in plain English sentences; it builds real, fast programs for Windows and Linux. Already on
0.1.0, 0.1.1, 0.1.2, 0.1.3 or 0.1.4? Run `alankar upgrade`.

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.5-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 131.5 MB | `796ed3f9f1c7066299f6b1894d302986627fd085c43da4f2fc534b327e30e26c` |
| `alankar-0.1.5-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 129.6 MB | `76e17f0902d3652ec6e57420121896677c4b99f80ae669fe52409ad2db593ff5` |
| `alankar-0.1.5-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 130.5 MB | `21fc02be645fc84b1fc6bc4fb2c535221430ac5d88728841d9f8b69f2f20ac6d` |
| `alankar-0.4.1.vsix` | the VS Code extension (unchanged since 0.1.0) | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

### Check your download

**The quick check (the checksum):**
- **Windows, in PowerShell:** `Get-FileHash alankar-0.1.5-windows-x64.exe -Algorithm SHA256`. The hash it shows
  must match the one in the table above (upper or lower case doesn't matter).
- **Linux, in the folder with the download and `SHA256SUMS`:** `sha256sum -c SHA256SUMS --ignore-missing`. It
  must say `OK` for your file.

**The stronger check (the signature):** with [minisign](https://jedisct1.github.io/minisign/), and the `.minisig`
file next to the download:

`minisign -Vm alankar-0.1.5-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`

The key number is 3158CAE1E2DD2F8B, the same key as every release before. It is also in the repository:
[`alankar/toolchain/alankar-signing.pub`](https://github.com/hackingnuts-dev/alankar/blob/v0.1.5/alankar/toolchain/alankar-signing.pub).

### Install

- **Windows:** run the installer. Open **Alankar Studio** from the Start menu, or open a new terminal and run
  `alankar doctor`, which should end with "Everything Alankar needs is here". Windows SmartScreen may warn about an
  unknown publisher: the installer isn't code-signed yet
  ([known limits](https://github.com/hackingnuts-dev/alankar/blob/v0.1.5/docs/release/known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.5-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **From 0.1.0 to 0.1.4:** `alankar upgrade`. It shows what changed, the size and the licences, and asks first;
  `alankar upgrade --back` returns to the version before.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

### What's new

The [changelog](https://github.com/hackingnuts-dev/alankar/blob/v0.1.5/docs/release/CHANGELOG.md):
- **Resizable game windows.** Write `create a resizable game window showing "Coin Run", 960 by 540`, and the
  player can drag the window bigger or smaller, or maximize it. Your game keeps its own size: it is shown as big as
  fits, with black bars where the shapes differ, so positions, `the screen width` and the mouse all stay in your
  game's own pixels. A click on a black bar isn't a click.
- **Full screen.** F11 switches any game window to full screen and back (unless your program uses the F11 key
  itself). `switch to full screen` and `leave full screen` do it from the program.
- **In a browser** (`alankar build for web`), a resizable game fits the page the same way. Browsers allow full
  screen only just after a key press or a click, so `switch to full screen` waits for one; F11 is the browser's own.
- **Your existing games look exactly as before:** a window that isn't resized is drawn the same, pixel for pixel.
- **Ask AI** knows about resizable windows and full screen, and the cookbook's "Make a game" page shows how.

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Memory:** 4 GB.
- **Disk:** about 700 MB installed on Windows, and 710 MB on Linux. A pillar downloaded later
  adds its own size, which Alankar says before it asks.
- **Games:** a graphics card with OpenGL 3.3 (almost every computer from the last ten years). Without it, a game
  says so and what to do.
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor, with a smaller download.
- **Ask AI and Fix with AI:** your own Claude or OpenRouter key (you pay the provider), or Ollama or LM Studio with
  a model on your computer. Pictures need a model that can see them.

### Known limits

[Known limits of 0.1](https://github.com/hackingnuts-dev/alankar/blob/v0.1.5/docs/release/known-limits.md). In
short: x86-64 Windows and Linux only; Studio is for Windows only; the installer isn't code-signed yet; Studio's
debugger pauses only in the program open in the tab, not in another file it uses; AI on the graphics card needs
NVIDIA.

### Tested

The files were built from commit 5647378, and the tests ran on it.
The tag v0.1.5 is at 6489e86, which adds only docs and a test fix to 5647378; Alankar's own code is unchanged.
- **Windows:** the full suite: 2735 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite: 2614 passed, 0 failed, 179 skipped.
- **A clean Windows 11 virtual machine:** installed with no administrator rights; `alankar doctor`; the demos (4
  ran, the AI one skipped without the AI pillar); a
  resizable game on the screen with real clicks and keys: resized with black bars, maximized, full screen with F11
  and from the program, every click landing on the right game pixel and none counted from a bar; Studio colouring
  the new sentences; then uninstalled.
- **Microsoft Edge:** a resizable game in the browser, clicks worked back past the bars; full screen checked by hand.
- **Each package, unpacked into a fresh folder:** `alankar --version`, `alankar doctor --core`, a program built and
  run; the demos with the Windows package (5 ran, 0 failed); nothing in any download names the build computer's
  home folder.
- **Speed:** against 0.1.4 on the six core tasks, the fastest of 10 runs each: none slower by more than 3%, with the
  same output (sort -4.5%, matrices +1.8%, primes -1.8%, planets -3.8%, text 0.0%, files -3.3%; planets timed again
  as the fastest of 30, after +6.7% in the first 10 runs, though its machine code is identical).

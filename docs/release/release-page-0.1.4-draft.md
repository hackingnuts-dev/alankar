## Alankar 0.1.4

A clear way to make a game's missing pictures and sounds, friendlier messages, and a steadier `alankar upgrade`,
on top of Alankar 0.1.3. Alankar is a programming language you write in plain English sentences; it builds real,
fast programs for Windows and Linux. Already on 0.1.0, 0.1.1, 0.1.2 or 0.1.3? Run `alankar upgrade`.

### Download

| File | For | Size | SHA-256 |
|---|---|---|---|
| `alankar-0.1.4-windows-x64.exe` | the Windows 10 and 11 installer (no administrator rights) | 131.5 MB | `7f0310090a73cda47644af64079774180dc63b7439e194965280c2d580ea6622` |
| `alankar-0.1.4-linux-x64.tar.xz` | 64-bit Linux (x86-64, glibc 2.28 or newer; AI on Linux: 2.32 or newer) | 129.6 MB | `5cd7b9331e869639899277045e62176a425ce8d3bafa5e3591f6bb641d0f32bc` |
| `alankar-0.1.4-windows-x64.tar.xz` | what `alankar upgrade` downloads on Windows | 130.5 MB | `754f98ffd6cfedc14ada63a2ac3daff350e2a3371d93f311054fd1553b37c62f` |
| `alankar-0.4.1.vsix` | the VS Code extension (unchanged since 0.1.0) | 454 KB | `c89b49fe100ec6bd38458bcfa1fb80210c24b4ceb6377ecea25286d9347486be` |
| `SHA256SUMS` and `*.minisig` | the checksums, and a signature for each file with the project's key | | |

### Check your download

**The quick check (the checksum):**
- **Windows, in PowerShell:** `Get-FileHash alankar-0.1.4-windows-x64.exe -Algorithm SHA256`. The hash it shows
  must match the one in the table above (upper or lower case doesn't matter).
- **Linux, in the folder with the download and `SHA256SUMS`:** `sha256sum -c SHA256SUMS --ignore-missing`. It
  must say `OK` for your file.

**The stronger check (the signature):** with [minisign](https://jedisct1.github.io/minisign/), and the `.minisig`
file next to the download:

`minisign -Vm alankar-0.1.4-windows-x64.exe -P RWSLL93i4cpYMWVGPXLFeR9hXJyeWH5NtdJKJPLYZhJWrrfbKsJDQWbP`

The key number is 3158CAE1E2DD2F8B, the same key as every release before. It is also in the repository:
[`alankar/toolchain/alankar-signing.pub`](https://github.com/hackingnuts-dev/alankar/blob/v0.1.4/alankar/toolchain/alankar-signing.pub).

### Install

- **Windows:** run the installer. Open **Alankar Studio** from the Start menu, or open a new terminal and run
  `alankar doctor`, which should end with "Everything Alankar needs is here". Windows SmartScreen may warn about an
  unknown publisher: the installer isn't code-signed yet
  ([known limits](https://github.com/hackingnuts-dev/alankar/blob/v0.1.4/docs/release/known-limits.md)).
- **Linux:** `tar -xf alankar-0.1.4-linux-x64.tar.xz`, then `./alankar/bin/alankar doctor`.
- **From 0.1.0, 0.1.1, 0.1.2 or 0.1.3:** `alankar upgrade`. It shows what changed, the size and the licences, and
  asks first; `alankar upgrade --back` returns to the version before.
- **VS Code:** Extensions, the `...` menu, Install from VSIX, then choose `alankar-0.4.1.vsix`.

### What's new

The [changelog](https://github.com/hackingnuts-dev/alankar/blob/v0.1.4/docs/release/CHANGELOG.md):
- **"Create the missing pictures and sounds", in Studio.** When a game names a picture or sound that isn't in its
  folder, the Output says so plainly ("player.png isn't in your game's folder; Alankar can make one for you") and
  shows an amber button. Press it, and Alankar makes a stand-in for each one, on your computer; press Run again.
  In a terminal: `alankar assets make "player.png"`.
- **Fix with AI knows an AI can't make pictures or sounds.** When the last run said some are missing, it first
  offers to create them: no AI is asked, nothing is sent, and it costs nothing. Or send the program to the AI
  anyway.
- **No OpenGL 3.3:** the friendly message, saying what is missing and what to do, now comes first, without
  raylib's two technical lines before it.
- **`alankar upgrade`:** never stops on a character your terminal can't show; while the list of versions is being
  updated it asks again, then says so honestly instead of blaming your internet connection.
- **Test runs of a game** (in Fix with AI, and `alankar probe`) allow a busy or slower computer more time, and a
  game that is truly stuck is now said to be stuck.
- **A picture or sound added to a game's folder is seen at the next Run.** Since 0.1.1, Run could reuse the
  game it built before and still say the file was missing (until the program's text changed).
- **The Linux download's helper scripts** (in `python/bin`, unused by Alankar) no longer carry the path of the
  folder the release was built in. The Linux downloads of 0.1.0 to 0.1.3 still do: please upgrade.

### Minimum computer

- **Processor and system:** a 64-bit x86-64 processor, with Windows 10 or 11, or Linux.
- **Memory:** 4 GB.
- **Disk:** about 680 MB installed on Windows, and 740 MB on Linux. A pillar downloaded later
  adds its own size, which Alankar says before it asks.
- **Games:** a graphics card with OpenGL 3.3 (almost every computer from the last ten years). Without it, a game
  says so and what to do.
- **AI on the graphics card:** an NVIDIA card. Without one, AI runs on the processor, with a smaller download.
- **Ask AI and Fix with AI:** your own Claude or OpenRouter key (you pay the provider), or Ollama or LM Studio with
  a model on your computer. Pictures need a model that can see them.

### Known limits

[Known limits of 0.1](https://github.com/hackingnuts-dev/alankar/blob/v0.1.4/docs/release/known-limits.md). In
short: x86-64 Windows and Linux only; Studio is for Windows only; the installer isn't code-signed yet; Studio's
debugger pauses only in the program open in the tab, not in another file it uses; AI on the graphics card needs
NVIDIA.

### Tested

The tests ran on commit 85e9243, the one tagged v0.1.4. The files were built from commit 8a660c2, and Alankar's code
hasn't changed since: only two tests and these notes have.
- **Windows:** the full suite: 2723 passed, 0 failed, 58 skipped.
- **Linux (Ubuntu in WSL, a fresh clone):** the full suite: 2603 passed, 0 failed, 178 skipped.
- **A clean Windows 11 virtual machine:** installed with no administrator rights; `alankar doctor`; the demos (4
  ran, the AI one skipped without the AI pillar); Studio's "Create the missing pictures and sounds" button (the
  next Run without a warning) and Fix with AI's question, with a game whose pictures and a sound were missing;
  with the virtual machine's 3D acceleration off, a game's no-OpenGL message without the technical lines; then
  uninstalled.
- **Each package, unpacked into a fresh folder:** `alankar --version`, `alankar doctor --core`, a program built and
  run; the demos with the Windows package (5 ran, 0 failed); nothing in any download names the build computer's
  home folder.
- **Speed:** against 0.1.3 on the six core tasks, the fastest of 10 runs each: none slower by more than 3%, with the same
  output (sort +2.3%, matrices -1.3%, primes -3.5%, planets -0.6%, text -1.0%, files +0.2%).

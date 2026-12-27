# Release checklist: Alankar 0.1.5

Built from the local branch `release-0.1.5` (from master at fa2f647, 0.1.4 released). Each step is ticked with its
proof: the output file's time, the commit hash in the run's first lines, and the pass/fail/skip counts. **Nothing
is merged into self-contained or master, pushed or published without the owner's OK at that step.**

## What's in 0.1.5 (the owner's plan, approved 2026-12-17)

| | What | Commits |
|---|---|---|
| 1 | **Resizable game windows:** `create a resizable game window ...`; the game keeps its size, shown as big as fits with black bars; the mouse in game pixels; a press on a bar isn't a click | 49ca72e, a555696 |
| 2 | **Full screen:** F11 (unless the program uses it), `switch to full screen`, `leave full screen`; refused at build time without a game window | 49ca72e, a555696 |
| 3 | **In a browser:** a resizable canvas fits the page; full screen waits for a key press or a click; F11 stays the browser's | a555696 |
| 4 | **The AI's rules and Orchard Catch, the reference, the editor's colouring, the cookbook** | a555696, 77057c9 |
| 5 | **The version and the changelog** | 5647378 |

## 1. Before building

- [x] The new tests: 11 window tests and the browser one passed (2026-12-26); coin_run's 120th frame from master
      (fa2f647) and from this branch byte-for-byte the same PNG, hidden and shown.
- [x] The owner approves the three screenshots (resized, maximized, full screen), 2026-12-26; in
      `build/shots/release-0.1.5`.
- [x] The terminal is not elevated: `whoami /groups` shows Medium Mandatory Level (S-1-16-8192), 2026-12-26.
- [x] Edge 159 on this PC, driven through its DevTools protocol (no download): a resizable game in a 1200 by 800
      window, 4 clicks landed on the right game pixels (200,150; 10,10; 390,290; 100,250) and clicks on both side
      bars weren't clicks. Full screen can't be tested reliably by a script (a browser grants it only to a real
      gesture): checked by the owner by hand instead (below).
- [x] The owner's hand check in Edge (`build/shots/release-0.1.5/coin_run_hand/coin_run_web/index.html`),
      2026-12-27: resizing kept the shape, with bars; F went full screen; a coin clicked was collected; a click on a
      bar did nothing; G left full screen; Esc left full screen too. All steps worked as written.
- [x] Both full suites on 5647378 (the version): Windows **2735 passed, 0 failed, 58 skipped**, 2 deselected (the
      timing tests, run on their own as before) (`full-windows.txt`, 2026-12-27 00:00:58, 22 min 24 s, 0 changed
      tracked files at the start and the end); Linux, a fresh clone, **2614 passed, 0 failed, 179 skipped**
      (`clone_suite.txt`, 18:15:24).
      The earlier administrator session left files this terminal (not elevated) can't open: `test-output\` and
      `.pytest_cache\`, and three bridge objects it compiled in `~\.alankar\cache\bridges\zig` (games_bridge-487b…,
      games_bridge-fba9…, media_bridge-9023…, 16:52 to 17:14). The first Windows run (17:52) errored in every test on
      `test-output\` (`full-windows-5647378-run1-test-output-denied.txt`); the second, with
      `--basetemp=build/test-output-0.1.5`, failed its hidden game runs on the bridge object ("AccessDenied") and was
      stopped (`full-windows-5647378-run2-cache-denied-stopped.txt`). The three bridge objects were removed by the
      owner from an elevated terminal (checked gone just before the third run started, 23:39 on 2026-12-26);
      `test-output\` and `.pytest_cache\` were left (the third run used `build/test-output-0.1.5` and no cache).
- [x] The laptop is on mains power (BatteryStatus 2 in the speed check and the demos; it was on battery at the start
      of the session and plugged in before them).

## 2. Build (from the committed release branch, nothing changed)

- [x] Windows, from 5647378 with 0 changed files (`bench/scripts/out/build-windows-0.1.5.txt`, 18:44:31): release
      and installer exit 0; "No secret keys"; "Nothing in the release names this computer's home folder", and 0
      matches in the .exe and the .tar.xz's files. Installer 131,518,730 bytes, `796ed3f9…7e30e26c`; .tar.xz
      130,549,888 bytes, `21fc02be…2f20ac6d`.
- [x] Linux, from 5647378 (WSL's 2057 "changed" files differ only in line endings: 0 with `--ignore-cr-at-eol`),
      into `~/alankar-release-0.1.5` (`build-linux-0.1.5.txt`, 18:51:17): exit 0; "No secret keys"; nothing names the
      home folder, and 0 matches of `/home/alank` in the .tar.xz's files. 129,642,440 bytes, `76e17f09…2db593ff5`.
- [x] Each package, unpacked into a fresh folder: `--version` says 0.1.5, `doctor --core` passes, a program runs;
      on Linux through a symlink too, and a pip script (`jsonschema`) runs from there
      (`check-windows-package-0.1.5.txt`, `check-linux-package-0.1.5.txt`, 18:51:26).
- [x] The demos with the Windows release's launcher, on mains: 5 ran, 0 skipped, 0 failed (`demos.txt`, 19:53,
      5647378).
- [x] **The 3% check against master** (fa2f647, 0.1.4), on mains, every output the same
      (`build/release-0.1.5/vs-master-10.txt`, 18:53:12): fastest of 10: sort -4.5%, matrices +1.8%, primes -1.8%,
      planets **+6.7%**, text 0.0%, files -3.3%. Planets looked at: the only change outside the games code is the
      translator passing F11 to a game's start; planets' optimised LLVM IR from master and from the release is the
      same, line for line (1719 lines); timed again as the fastest of 30 (`vs-master-30.txt`, 18:53:45): **-3.8%**.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

The host script is `bench/scripts/runs/clean/vm_pass.sh` (0.1.4's wasn't kept: written again from its log), the
driver `bench/scripts/runs/clean/vm_studio_015.py`, run inside the VM by the installed Alankar's own Python, from
the Run box, with 3D acceleration on. Results: `build/clean-machine/results-0.1.5`. Nothing about OpenGL changed in
0.1.5, so the 3D-off part of 0.1.4's pass isn't repeated.

The pass on 5647378's installer ran four times; the first three are kept in `results-0.1.5-run*`:
1. The guest service refused the next command after the install phase (it passed): the host script now waits for
   it again and tries each step up to 5 times.
2. The host's sign-in options came after `run ... --`, so its own polling never reached the guest and it saw no
   picture requests: the driver ran to the end (one click expected one pixel off by the driver's own sum: the bridge
   starts the picture at a whole pixel, `floorf`, as the driver now does); copied out and uninstalled by hand.
3. Everything passed, but one picture was taken late (the host was slower than the driver's fixed 6 s wait), so 04
   and 05 were the same moment: the driver now waits until the host has taken each picture.

The fourth, complete (`build/clean-machine/results-0.1.5`, `vm-pass.log` 19:50:11):

- [x] The installer's SHA-256 matches (`796ed3f9…`); the share refused a write; installed in 49 s (exit 0); a new
      terminal finds `alankar 0.1.5`; doctor "Everything Alankar needs is here"; a program built and run; the demos
      4 ran, 1 skipped (AI), 0 failed (`test-install.txt`, 19:48:19).
- [x] `alankar install games` exit 0 (raylib 6.2 downloaded, its SHA-256 matched, built); an old-style game hidden,
      60 frames: exit 0.
- [x] The resizable game on the VM's 1024 by 768 screen, with real clicks and keys: its own size (inside exactly 480
      by 320); resized to 1000 by 420 with bars at the sides; maximized; F11: the window covers exactly 0, 0, 1024,
      768, and F11 again puts it back; the program's own `switch to full screen` (F) and `leave full screen` (G) the
      same; Escape closes it, exit 0. The game showed exactly the 6 clicks made, in its own pixels (240,160; 20,20;
      460,300; 240,160; 100,200; 400,50), and neither click on a bar (`driver-report-main.txt`, problems: 0; shots
      01–06).
- [x] Studio colours `create a resizable game window`, `switch to full screen` and `leave full screen` (shots 07–08).
- [x] Uninstall exit 0; nothing left but `.alankar` (74.9 MB), as the known limits say (`test-uninstall.txt`,
      19:50:05).
- [x] **The owner approves the screenshots** (01 to 08), 2026-12-27.

## 4. Sign (the owner, with the key on their USB drive)

- [x] The files to publish in `build/release-0.1.5/publish`, with `SHA256SUMS`: the three 0.1.5 files and the
      unchanged `alankar-0.4.1.vsix` (`c89b49fe…`, from 0.1.4's publish folder); `sha256sum -c SHA256SUMS` OK for
      all four.
- [x] `python -m alankar.tools.release versions-add` adds 0.1.5 (stable, dated 2026-12-26: to be dated again and
      signed again if it is published on another day) to a copy of the published `versions.toml` (downloaded from
      the `versions` release on 2026-12-26: byte for byte 0.1.4's signed list, and its signature too), in
      `build/release-0.1.5/versions`: plain ASCII (0 non-ASCII lines); the diff adds only 0.1.5's entry. Not
      signed on 2026-12-26, so made again on 2026-12-27 (00:11), dated 2026-12-27, from the published list
      downloaded again that day (unchanged, same SHA-256), with the same three change lines: the only difference
      from the 26th's file is the date line; 0 non-ASCII lines. The 26th's file is kept as
      `versions-2026-12-26.toml`.
- [x] The owner signs the five files (the three, the vsix, `SHA256SUMS`) and `versions.toml` with minisign (key
      3158CAE1E2DD2F8B); 6 `.minisig` files (2026-12-27 00:12:38 to 00:12:45).
- [x] `python bench/scripts/runs/verify_release_signatures.py` on `publish` (5 files, 0 problems) and on the signed
      list, checked in a folder of its own without the two unsigned comparison files (1 file, 0 problems); a
      changed copy refused both times; `sha256sum -c SHA256SUMS` OK for all four.
- [x] The secret-key scan (`alankar.tools.secrets_check`'s own checks) on the repository's 2663 tracked files and
      every file under `build/release-0.1.5` (each folder with its count; the 6 `.minisig` files are not keys):
      0 secret keys (`bench/scripts/out/secret-scan-0.1.5-signed.txt`, 937ee9d, 2026-12-27 00:13:44). The
      command line `python -m alankar.tools.secrets_check PATH` scans folders: given a file, it looks at
      nothing and still says "No secret keys", so the release's files are scanned through their folders.

## 5. Publish

Each step with the owner's OK, asked separately.

- [x] The owner approves `docs/release/release-page-0.1.5-draft.md`, 2026-12-27; then, with the line "The tag
      v0.1.5 is at 6489e86, which adds only docs and a test fix to 5647378; Alankar's own code is unchanged."
      added to its Tested section, approved again.
- [x] Both full suites on the final commit, 6489e86: Windows 2735 passed, 0 failed, 58 skipped
      (`full-windows-6489e86.txt`, 01:30:55, 0 changed tracked files at the start and the end); Linux, a fresh
      clone, 2614 passed, 0 failed, 179 skipped (`clone_suite-6489e86.txt`, 01:17:29); the two leave-full-screen
      tests 5 of 5 on Linux (`fullscreen-5x.txt`, 01:18:31). On 5eab538 (the commit before) Windows passed (2735,
      0, 58) but Linux failed those two tests (2612 passed, 2 failed, 179 skipped: `clone_suite-5eab538-try1.txt`):
      the tests took their picture 3 frames (a few milliseconds) after leaving full screen, and under WSL the
      window is often put back later than that. Alone: 1 of 6 passed on Ubuntu in WSL with three monitors and with
      one (`fullscreen-3x-5eab538*.txt`), 5 of 6 in alankar-desk (Ubuntu 24.04, no updates since 2026-12-08) with
      the signed 0.1.5 release (`build/fs-check/desk_fullscreen.txt`), and 6 of 6 with the picture at frame 60
      (`fullscreen-wait60-3x-5eab538.txt`). 6489e86 gives the window 2 seconds, real time, to be back; Alankar's
      code is unchanged.
- [x] self-contained and master fast-forwarded from fa2f647 to 6489e86, v0.1.5 tagged there (annotated, "Alankar
      0.1.5"), the three pushed together, 2026-12-27 01:31; GitHub's three runs pass (52069244704 for v0.1.5,
      52069245092 for master, 52069245205 for self-contained: each Windows 2099 passed, 694 skipped; Linux 2568
      passed, 225 skipped).
- [x] The release published with the approved notes (the page without its first heading, as for 0.1.4) and the 10
      files (2026-12-27 07:19:39 UTC; the latest release); downloaded back into a new folder: each file the same
      bytes as the publish folder, `sha256sum -c` OK for all four, five signatures verified and a changed copy
      refused (`build/release-0.1.5/release-0.1.5-downloaded.txt`, 02:19:48).
- [x] The list of versions replaced with `python -m alankar.tools.release versions-publish` (no gap), the signed
      list dated 2026-12-27; the list there before was the one 0.1.5's was made from (checked just before, same
      SHA-256), and the new one only adds 0.1.5 (`versions-publish-0.1.5.txt`, 02:20:18); GitHub's copy downloaded
      fresh: the same bytes as the signed pair, only `versions.toml` and its signature in the release, verified,
      a changed copy refused (`verify-signatures-0.1.5-versions-live.txt`, 02:20:31). This PC's installed 0.1.4
      (`alankar upgrade --check`) offers 0.1.5 (130.55 MB to download, 696.00 MB installed), exit 0, and still
      runs 0.1.4 (`upgrade-check-0.1.4.txt`, 02:20:46); the same in a console window of its own
      (`upgrade-check-terminal.png`, 02:21:06).

## 6. After the release

- [x] docs/handoff.md updated (2026-12-27).
- [x] docs/release/CHANGELOG.md: 0.1.5 dated 2026-12-27.

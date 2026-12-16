# Release checklist: Alankar 0.1.3

Built from the local branch `release-0.1.3` (from master at 0.1.2's 1cc797a). Each step is ticked with its proof:
the output file's time, the commit hash in the run's first lines, and the pass/fail/skip counts. **Nothing is
merged into self-contained or master, pushed or published without the owner's OK at that step.**

## What's in 0.1.3 (the owner's list, 2026-12-13 and 14)

| | What | Commits |
|---|---|---|
| 1 | **A ✕ on every Studio tab**, Close tab and Close other tabs | c4c4f33 |
| 2 | **Pictures and short videos** in Ask AI and Fix with AI | 8c20f27 |
| 3 | **A taken port named** (the program holding it, and a free one); the demos check first | 9df8b41 |
| 4 | **The AI's changes reviewed before they go in** (a diff; Apply all, Apply selected, Reject) | c1eddae |
| 5 | **A debugger in Studio** for beginners | c1eddae |
| 6 | **No OpenGL 3.3:** a game says what is missing and what to do; doctor names the OpenGL | b4c5d1b |
| 7 | **The QEMU serial-port race** fixed | b4c5d1b |
| 8 | **LibTorch for the processor on Windows** (`[libtorch_cpu]`, pinned with the owner's OK) | b4c5d1b, and the version commit |

Not in 0.1.3 (later): the browser plan for games; the Kenney CC0 packs (ask the owner first).

## 1. Before building

- [ ] The laptop is on mains power, and no model is loaded in LM Studio.
- [ ] **Both full suites, one after the other, on the release branch's commit** (`bench/scripts/runs/two_suites.sh`):
      Windows (`bench/scripts/out/full-windows.txt`), then Linux (`bench/scripts/runs/linux/clone_suite.txt`).
      - b4c5d1b (before the version commit): Windows 2026-12-14 16:10:08, 2705 passed, 0 failed, 58 skipped; Linux
        16:20:47, 2591 passed, 1 failed, 171 skipped: the flaky form test (Fix later in the handoff), this time
        with "and there also" typed into its Name box ahead of "Asha Rao": not text from any test; most likely
        keys typed on the Windows desktop while the form's WSLg window had the focus. Kept in
        `bench/scripts/runs/linux/clone_suite-b4c5d1b-run1-form.txt`. Alone, on a fresh clone each time, it passed
        5 of 5 (`build/form-repeat.txt`, 16:23:59 to 16:30:39, b4c5d1b).

## 2. Build (from the committed release branch, nothing changed)

- [x] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.3 bash bench/scripts/runs/win_release_build.sh`. It prebuilds
      the bridge to LibTorch for both Windows builds (NVIDIA and processor), so both must be installed here.
      From 8d00d4b, 0 changed tracked files: release and installer exit 0; "No secret keys"; no home paths.
      `alankar-0.1.3-windows-x64.exe` 131,487,173 bytes, `2c5bb08d8d3ef8080a44f0650263d7b03fe5a1651dbcbe3e03fed82902eccfc3`;
      `alankar-0.1.3-windows-x64.tar.xz` 130,521,504 bytes, `5ab91a9d2af79746748f473901582156ea283603c4236cc6fc703702ada1fb17`.
      (Earlier builds from 43cbb61 and 4b44d03 are kept beside it, not to publish.)
- [x] Linux: `bench/scripts/runs/linux/build_release.sh` into `~/alankar-release-0.1.3`, from 8d00d4b: exit 0, "No
      secret keys"; `alankar-0.1.3-linux-x64.tar.xz` 129,619,192 bytes,
      `36b103a6b89d02851f2a7c8008d990eaf9379fbfab113dd53be54b7447b75acd`.
- [x] Each package, unpacked into a fresh folder: `--version` says 0.1.3, `doctor --core` passes, a program runs
      (`build/release-0.1.3/check-linux-package.txt`, `check-windows-package.txt`).
- [x] The demos with the Windows release's launcher: 5 ran, 0 skipped, 0 failed, on mains
      (`build/release-0.1.3/demos.txt`).
- [x] **The 3% check against master** (1cc797a), on mains: fastest of 10 (`vs-master-10.txt`, 20:37 to 20:38): every
      output the same; sort_numbers -0.1%, multiply_matrices +2.5%, find_primes +0.2%, simulate_planets -0.1%,
      process_text +0.6%, read_write_files +3.5%. Timed again, fastest of 30 (`vs-master-30.txt`):
      read_write_files -2.3%, multiply_matrices -1.1%. Nothing in 0.1.3 touches reading or writing files.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

The driver is `bench/scripts/runs/clean/vm_studio_013.py`, run inside the VM by the installed Alankar's own Python,
in two parts: 'main' with 3D acceleration on, then 'nogl' with it off (the VM started again; the snapshot is left
as it was). Results: `build/clean-machine/results-0.1.3`; screenshots: `build/clean-machine/shots/release-0.1.3`.

The first pass (installer from 43cbb61, `459aba83...386a457df`, 2026-12-14 17:20 to 17:39): the install phase
passed (SHA-256 matched, installed in 81 s, 0.1.3, doctor "Everything Alankar needs is here", demos 4 ran, 1
skipped, 0 failed); the tab ✕ and the debugger were right (shots 03 and 04). Two problems stopped it: the driver's
Fix with AI step (a ctypes argument type in the driver, not Studio: fixed in the driver), and `alankar install ai`:
LibTorch's check stopped with "MSVCP140.dll was not found" (a clean Windows has no C++ runtime; fixed: the runtime
the release carries goes next to programs using LibTorch and on its tools' PATH).

The second pass (installer from 4b44d03, `ceb688aa...ec59d5d1`, 18:33 to 18:54): installed in 92 s; `alankar install
ai --yes` exit 0 with no NVIDIA card: it chose LibTorch for the processor, its check's answer was right (13.9 ms);
a network program ran; doctor "Everything Alankar needs is here"; a game built and ran hidden with 3D on. With 3D
off, the game from the command line gave the OpenGL message ("offers only OpenGL 1.1.0 (GDI Generic)"); the
uninstall exit 0. Not shown, both from the driver: a picture in Fix with AI reached Studio, but the stand-in
LM Studio didn't say the model reads pictures ("type": "vlm"), so Studio rightly wouldn't send it and no review
came; and Studio's shot of the OpenGL message was taken before the game had run (it waited on the wrong tab).
Both fixed in the driver. The tab ✕ was then made darker and 2 pixels thick at 100% (8d00d4b; both suites passed
on it: Windows 2705 passed, 0 failed, 58 skipped, 19:16:10; Linux 2592 passed, 0 failed, 171 skipped, 19:26:32).

The third pass (installer from 8d00d4b, `2c5bb08d...eccfc3`, from 19:44) installed (in 381 s) and showed the new ✕
and the debugger, then the VM itself froze (its clock stopped; the host couldn't reach it; the host was idle, on
mains); it was powered off after the 10-minute limit. Kept in `shots/release-0.1.3-third-pass-froze`.

The fourth pass, the same installer from the snapshot again (2026-12-14 20:12 to 20:28), passed every step below.
Results: `build/clean-machine/results-0.1.3`; screenshots: `build/clean-machine/shots/release-0.1.3`.

- [x] The installer's SHA-256 matches (`2c5bb08d...eccfc3`); installed in 58 s (exit 0); `alankar --version` says
      0.1.3; doctor "Everything Alankar needs is here"; the demos: 4 ran, 1 skipped, 0 failed.
- [x] Studio: the tab ✕, dark and 2 pixels thick at 100%, highlighted under the mouse (shot 03).
- [x] Studio: the debugger: a red dot on line 4, paused there twice, the explanation, stars 2 (was 0) and night 2
      (was 1) in green, Stop (shot 04).
- [x] Studio: a picture in Fix with AI: its preview with a ✕, the model named as free and on this computer, "With
      1 picture (about 960 tokens ...)"; the stand-in AI asked 0 times before Send, then once with 1 picture (shot 06).
- [x] Studio: the review of the AI's changes: "The AI changed 1 place", `shwo` in red and `show` in green, Apply
      all, Apply selected (1 of 1), Reject (shot 08); after Apply all the editor has the fix and the file on disk is
      as it was.
- [x] `alankar install ai --yes` exit 0: "There is no NVIDIA graphics card here, so this is LibTorch built for the
      processor only"; its check's answer right; a network program ran; doctor "Everything Alankar needs is here".
- [x] With 3D acceleration off: the game, from the command line and in Studio, says "it needs OpenGL 3.3, and this
      computer's graphics driver offers only OpenGL 1.1.0 (GDI Generic). What to do: ..." (shot 11). Doctor's
      OpenGL line wasn't kept (the driver keeps only the end of doctor's output); its test covers it.
- [x] Uninstall exit 0: the install folder, PATH, Start menu, shortcut and .alk type gone; only `.alankar` left.
- [x] **The owner approves the screenshots** (2026-12-14).

## 4. Sign (the owner, with the key on their USB drive)

- [x] The files to publish in `build/release-0.1.3/publish`, with `SHA256SUMS` (`sha256sum -c`: 4 OK): the three
      0.1.3 files above and the unchanged `alankar-0.4.1.vsix`.
- [x] `python -m alankar.tools.release versions-add` adds 0.1.3 (stable, 2026-12-14; 695,964,892 bytes installed
      on Windows, 708,088,795 on Linux) to a copy of the published `versions.toml` (`build/release-0.1.3/versions`;
      the published one, the same as 0.1.2's signed list, kept beside it as `versions-published.toml`). The diff
      adds only 0.1.3's entry.
- [x] The owner signs the five files and `versions.toml` with minisign (key 3158CAE1E2DD2F8B), 2026-12-14 20:56.
- [x] `python bench/scripts/runs/verify_release_signatures.py`: `publish` (20:57:48: 5 files, 0 problems, a changed
      `SHA256SUMS` refused); `versions-signed`, the signed list alone (20:57:48: 1 file, 0 problems, a changed copy
      refused).
- [x] The secret-key scan (`python -m alankar.tools.secrets_check`): the repository, `publish`, `versions-signed`
      and the Windows release folder (21:08:02), the Linux release folder in WSL (21:08:04): "No secret keys" in
      each.

## 5. Publish

Each step with the owner's OK, asked separately.

- [x] The owner approves `docs/release/release-page-0.1.3-draft.md` (2026-12-14).
- [x] Both full suites on the final commit e4e3d35: Windows 2705 passed, 0 failed, 58 skipped (2026-12-14 21:30:28);
      Linux, the first run 1 failed (`test_reading_the_graphics_card_is_quick`, 3.7 s: the graphics card was busy
      with LM Studio's models, not Alankar's; kept as `clone_suite-e4e3d35-gpu-busy.txt`), and after the owner
      unloaded them 2592 passed, 0 failed, 171 skipped (22:02:09).
- [x] self-contained and master fast-forwarded to e4e3d35, tagged v0.1.3 (annotated), pushed (22:02:33; 11
      commits, 47 files, no binaries, personal details or key-like lines).
- [x] **GitHub's runs on e4e3d35 failed on Windows** (Linux passed): 8 tests (2080 passed, 675 skipped), all from
      the runner, none from Alankar. Six were game tests on a computer without OpenGL 3.3 that conftest.py's skip
      missed: it looked for "OpenGL" in pytest's shortened failure text, where the new no-OpenGL message puts it
      after raylib's lines, and `test_studio_ask_ai.py` wasn't in its list of files. Two were windows taller than
      the runner's 1024 by 768 screen at 150% and 300%. With the owner's OK, a tests-only fix, 2e6afcf: a game
      test is found by what it is, in any file (it creates a game window, or its whole failure text names OpenGL
      or GLFW); a window the screen can't hold even at its smallest is skipped, saying why. The two changed files
      94 passed (22:38:37); both full suites on 2e6afcf: Windows 2705 passed, 0 failed, 58 skipped (23:02:35, 0
      changed files at the start and end), Linux 2592 passed, 0 failed, 171 skipped (23:12:52). master and
      self-contained pushed to 2e6afcf (23:14:29); the tag stays on e4e3d35, which the files are built from.
      GitHub on 2e6afcf: master (49716610551) and self-contained (49716610733) both passed, Linux 2545 passed and
      Windows 2079 passed, 0 failed. (One case is skipped there that passed before: the 0.1.4 list, item 5.)
- [x] The release published (2026-12-15 23:47:41, Latest) with the approved notes and the 10 files. Downloaded
      back into `build/release-0.1.3/downloaded`: the 10 files the same as those uploaded, `sha256sum -c` 4 OK, the
      signatures 5 files, 0 problems, a changed `SHA256SUMS` refused (23:48:01).
- [x] `versions.toml` and its signature replaced in the release tagged `versions`; 0.1.2's kept in
      `build/release-0.1.3/versions-0.1.2-backup` (its signature verified). The first replacement (23:53:30)
      checked out, but a fresh 0.1.2 install's `alankar upgrade --check` with its output redirected stopped with
      "UnicodeEncodeError ... '✕'" (exit 1) on the list's "a ✕ on every Studio tab"; in a terminal window it
      worked. With the owner's choice, that line now says "a close button on every Studio tab" (the only non-ASCII
      character in the list); the owner re-signed it (2026-12-16 00:04), uploaded 00:05:14. Downloaded back: both
      files the same, 1 file, 0 problems, a changed copy refused; the public address serves the new list. A fresh
      0.1.2 install (the published Windows package): `upgrade --check` redirected exit 0, offering 0.1.3 with its
      five changes (00:05:24); in a terminal window exit 0 (00:05:29). (Also seen: for a few seconds while the
      files were replaced, the address answered 404 and 0.1.2 said "no internet connection?": the 0.1.4 list,
      item 4.)

## 6. After the release

- [x] docs/handoff.md updated; the 0.1.4 list has the upgrade output, 404 message and previews-test items.
- [x] Claude Desktop's `alankar` entry: the owner upgraded the installed copy to 0.1.3 (`alankar upgrade`), which
      the entry runs, so no change was needed. The connector check against it: 11 passed, 0 failed (2026-12-16
      00:08:53).

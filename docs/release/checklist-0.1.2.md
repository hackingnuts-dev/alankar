# Release checklist: Alankar 0.1.2

Built from the local branch `release-0.1.2` (from master at 0.1.1's e19c0d8). Each step is ticked with its proof:
the output file's time, the commit hash in the run's first lines, and the pass/fail/skip counts. **Nothing is
merged into self-contained or master, pushed or published without the owner's OK at that step.**

## What's in 0.1.2 (the owner's list, 2026-12-12)

| | What | Commits |
|---|---|---|
| 1 | **Missing sounds and pictures:** a game runs on without one; 7 built-in sounds and 9 pictures made by code; `alankar assets`; Studio's Run > Create placeholders | 6f26b7f, bf5861b, 47ffd41 |
| 2 | **Fix with AI** in Studio (Ctrl+Shift+K): fixes the program in the current tab until the checker passes and it runs 10 s; Alankar's own sure fixes first; just the broken lines for a longer program; never worse than before | 49fe1fc, a129b22, a3db719, e71766a |
| 3 | **The smarter AI:** a games section, with two worked and tested games, in the full and short guides | a3db719 |
| 4 | **The Answer box:** a question puts the cursor there, highlighted, and waits; the cursor goes back to the code after | c8bd7d3, 3a747e0 |
| 5 | **Tabs** in Studio: each with its own program, output and run; reopened next time | 8f5b2a2 |
| 6 | The owner's run-and-gun game as the main test (copies in `build/`, never the owner's file) | |

Not in 0.1.2 (in 0.1.3): the Studio debugger, LibTorch's processor build, the browser plan. Not yet placed:
"Package as a Windows game", and a run-and-gun task in the AI benchmark (ask the owner).

## 1. Before building

The release commit is e71766a: after the first pass at 37734dc, the owner asked for three fixes (the hidden game
frames, the Fix with AI window's cut-off text, the Sticky Keys box in the VM), so everything below was done again
at e71766a. The first round's proof is kept: `full-windows-37734dc.txt`, `clone_suite-37734dc.txt`, and
`build/clean-machine/pass-37734dc-0.1.2`.

- [x] The laptop is on mains power (status 2), and no model is loaded in LM Studio ("No models are currently
      loaded"), checked 2026-12-12 before the suites.
- [x] **Both full suites, one after the other, on the release branch's commit:** Windows
      (`bench/scripts/runs/two_suites.sh`: `bench/scripts/out/full-windows.txt`), then Linux (a fresh clone of the
      branch: `bench/scripts/runs/linux/clone_suite.txt`). 0 failed in each.
      - e71766a: Windows 2026-12-12 23:54:31, 2658 passed, 0 failed, 58 skipped (0 changed tracked files at the
        start and the end); Linux 2026-12-13 00:04:25, 2565 passed, 0 failed, 151 skipped. Copies:
        `full-windows-e71766a.txt`, `clone_suite-e71766a.txt`.

## 2. Build (from the committed release branch, nothing changed)

All by one script, one step after another (each step's output in `build/release-0.1.2-chain/`), 00:05 to 00:43
on 2026-12-13.

- [x] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.2 bash bench/scripts/runs/win_release_build.sh`.
      - e71766a, 0 changed tracked files; release exit 0, installer exit 0; no secret keys.
        `alankar-0.1.2-windows-x64.exe` 131,431,788 bytes, SHA-256
        `0881d4b7213088d6d5054ef69437005b467eefdfda0427de37233f69dfc52027`; `alankar-0.1.2-windows-x64.tar.xz`
        130,501,288 bytes, `1babf59735183e991409edf920db6a28512b131df57398a3b182fc692facc879`.
- [x] Linux: `bench/scripts/runs/linux/build_release.sh` into a new folder (`~/alankar-release-0.1.2b` in WSL).
      - e71766a (WSL's git counted 2058 changed files: line endings only, 0 differ beyond them); exit 0; no secret
        keys. `alankar-0.1.2-linux-x64.tar.xz` 129,615,064 bytes, SHA-256
        `e4679a9a7b8ed2cadda662a14844db2b5dd3e9ab205c20235edb096eeebd529e`.
- [x] Each package, unpacked into a fresh folder: `--version` says 0.1.2, `doctor --core` passes, a program runs.
      - Windows and Linux: "alankar 0.1.2", "Everything Alankar needs is here.", run exit 0. `alankar mcp` with the
        Windows package: 11 passed, 0 failed.
- [x] The demos with the Windows release's launcher.
      - `build/release-0.1.2/demos.txt`, on mains: 5 ran, 0 skipped, 0 failed.
- [x] **The 3% check against master** (`release_vs_master.sh`, fastest of 10, mains power).
      - `build/release-0.1.2/vs-master-10.txt`, master 28306ac, on mains: sort_numbers -0.4%,
        multiply_matrices -4.3%, find_primes +0.4%, simulate_planets +2.1%, process_text -0.3%,
        read_write_files -2.9%; the same output in each.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

The driver is `bench/scripts/runs/clean/vm_studio_012.py`, run inside the VM by the installed Alankar's own Python.
Results: `build/clean-machine/results-0.1.2`; screenshots: `build/clean-machine/shots/release-0.1.2`. The pass
ran 00:31 to 00:43 on 2026-12-13 (3D on for OpenGL, set after the restore; the snapshot is unchanged).

- [x] The installer's SHA-256 matches; it installs with no administrator prompt; `alankar --version` says 0.1.2;
      `doctor` answers 0; the demos run.
      - Matches: True; installer exit 0 after 77 s; 675 MB installed; "Everything Alankar needs is here."; the
        demos 4 ran, 1 skipped (AI), 0 failed.
- [x] Windows' Sticky Keys shortcut is off in the VM before anything runs (it covered the game in an earlier pass).
      - "Sticky Keys shortcut off: True (flags 0x1fe -> 0x1f2; shortcut active now: False)"; shot 15 is clear.
- [x] Studio: tabs (two programs, each with its own output; reopened after closing Studio).
      - Shots studio-01, 05, 06; reopened: studio-08 and 09 (both tabs back).
- [x] Studio: the Answer box (focused, highlighted, waits; "abc" asked again).
      - Shots studio-02, 03, 04 and 07: "Please type a whole number, for example 42."; 4 answered it.
- [x] Studio: Fix with AI with the stand-in AI (the test-run box said before Send; the fixed program in the
      editor, not saved).
      - Shots studio-10, 11 (the whole first paragraph, "Ctrl+Z puts back what was there.", shows), 12, 13: the
        stand-in asked 0 times before Send, 1 after; "fixed it in 1 try"; the file on disk unchanged.
      - The window fits its text at 100, 125, 150, 175 and 200%: `tests/test_studio_ask_ai.py`
        (`test_the_asking_popups_fit_their_text_at_each_scaling`, Fix with AI and Ask AI, measured from outside
        Studio); it failed 6 of 10 with the old code (the paragraph needed 51 pixels and had 44 at 100%).
- [x] The built-in sounds and pictures (`alankar assets`, `alankar assets missing`), and the owner's game copy
      running with them.
      - 7 sounds and 9 pictures listed; 11 made for the game; raylib 6.2 downloaded (size and SHA-256 matched).
      - Played hidden, as Fix with AI's test run plays it: 150, 300 and 480 frames, exit 0 each, the drawing
        check finding something drawn on every frame it looked at (4 of 4, 6 of 6, 9 of 9); shots 14 are those
        frames. `alankar probe contra-art.alk`: "It ran for 10 s of game time without a problem." Shown on the
        screen: shot 15. (Silent: the VM has no sound output.)
      - Why the earlier shots 14 were black (`build/clean-machine/frames-check`): the same game built with the old
        and the new games bridge, in the clean VM. The old one read the window's own pixels and got every byte 0,
        hidden and shown alike; the new one, hidden, gave real frames. The game was always drawing.
- [x] Uninstall leaves only `.alankar`.
      - Uninstaller exit 0; the PATH entry and the uninstall entry gone; `C:\Users\tester\.alankar` (75 MB, with
        the raylib download) left.
- [x] **The owner approves the screenshots.**
      - 2026-12-13: "real game frames, the full Fix dialog text, no Sticky Keys pop-up". The built files checked
        again the same morning: all four SHA-256s as above (the VS Code extension 0.4.1 unchanged since 0.1.1,
        `c89b49fe…486be`).

## 4. Sign (the owner, with the key on their USB drive)

- [x] The files to publish in `build/release-0.1.2/publish`, with `SHA256SUMS` (`sha256sum -c`: 4 OK): the three
      0.1.2 files above and the unchanged `alankar-0.4.1.vsix`.
- [x] `python -m alankar.tools.release versions-add` adds 0.1.2 (stable, 2026-12-13; 695,273,007 bytes installed
      on Windows, 708,042,729 on Linux) to a copy of the published `versions.toml`
      (`build/release-0.1.2/versions`, the published one kept beside it).
- [x] The owner signs the five files and `versions.toml` with minisign (key 3158CAE1E2DD2F8B), 2026-12-13 13:14.
- [x] `python bench/scripts/runs/verify_release_signatures.py`: `publish` (13:17:11: 5 files, 0 problems, a changed
      `SHA256SUMS` refused); `versions-signed`, the signed list alone (13:27:17: 1 file, 0 problems, a changed
      copy refused).
- [x] The secret-key scan (`python -m alankar.tools.secrets_check`): the repository (13:27:29), `publish`,
      `versions-signed` and the Windows release folder (13:27:36), the Linux release folder in WSL: "No secret
      keys" in each.

## 5. Publish

Each step with the owner's OK, asked separately.

- [x] The owner approves `docs/release/release-page-0.1.2-draft.md` (2026-12-12).
- [x] Both full suites on the final commit, with no model loaded, on mains power, before merging: 7a8b879. The
      first try failed one Windows test (QEMU couldn't open its serial port, a race; it passed alone, 14:05:17;
      in the 0.1.3 list), so both ran again, one after the other: Windows 2658 passed, 0 failed, 58 skipped
      (2026-12-13 14:26:10); Linux 2565 passed, 0 failed, 151 skipped (14:36:08).
- [x] self-contained and master fast-forwarded to 7a8b879 (master in its worktree, `build/master-worktree`), tagged
      v0.1.2 (annotated, on 7a8b879), pushed (14:49:31). release-0.1.2 stays local.
- [x] GitHub's runs on 7a8b879 (both branches and the tag): Linux passed; Windows failed 11 tests, none about the
      release's files: 7 game tests added in 0.1.2 need OpenGL 3.3, which the runner lacks, and their files weren't
      in conftest.py's `GAME_WINDOWS`; 4 popups-fit tests at 175% and 200% had a popup wider than the runner's
      1024-pixel screen. Fixed in 98edc1d (tests and docs only: those skip there, saying why). Both suites on it:
      Windows 2658 passed, 0 failed, 58 skipped (16:03:37); Linux 2565 passed, 0 failed, 151 skipped (16:14:01).
      Pushed to self-contained and master (16:14:13), the tag left at 7a8b879; GitHub's runs on 98edc1d passed
      (Linux and Windows, both branches; Windows skipped the 11 with their reasons).
- [x] The release published (2026-12-13 16:44:41, Latest, 10 files, the approved notes without their heading);
      downloaded back (`build/release-0.1.2/downloaded`): every file identical, `sha256sum -c` 4 OK, 5 signatures
      verified and a changed copy refused.
- [x] `versions.toml` and its signature replaced in the release tagged `versions` (2026-12-14 08:32:44), the 0.1.1
      ones backed up first (`build/release-0.1.2/versions-backup-0.1.1`); downloaded back: identical to the signed
      copies, the signature verified, a changed copy refused. A fresh 0.1.1 copy's `alankar upgrade --check`
      offers 0.1.2 (08:34:30: 130.50 MB to download, 695.27 MB installed).

## 6. After the release

- [x] docs/handoff.md updated (2026-12-14).
- [ ] Ask the owner before pointing Claude Desktop's `alankar` entry at 0.1.2, or upgrading the 0.1.1 install on
      this PC.

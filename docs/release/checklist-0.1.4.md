# Release checklist: Alankar 0.1.4

Built from the local branch `release-0.1.4` (from master at ac819b5, 0.1.3 released). Each step is ticked with its
proof: the output file's time, the commit hash in the run's first lines, and the pass/fail/skip counts. **Nothing
is merged into self-contained or master, pushed or published without the owner's OK at that step.**

## What's in 0.1.4 (the owner's list, 2026-12-16)

| | What | Commits |
|---|---|---|
| 1 | **No OpenGL 3.3:** raylib's two technical GLFW/SYSTEM lines held back; the friendly message first | e4e3eba |
| 2 | **`alankar upgrade`'s output survives any character** | b1eab76 |
| 3 | **An honest message** while the list of versions is being replaced (asked again after 5 and 15 s) | b1eab76 |
| 4 | **The list of versions replaced without a gap** (`release versions-publish`) | b1eab76 |
| 5 | **The previews test checks against the whole screen** (tests only) | 6d168e6 |
| 6 | **A game's missing pictures and sounds:** plain words, and Studio's "Create the missing pictures and sounds" button | b1c942f |
| 7 | **Fix with AI asks first** when files are missing (no AI asked, nothing sent, no cost) | 98f1d75 |
| 8 | **A hidden game test run may take a minute of real time**; a stuck one is said to be stuck | 9d8ef16 |
| 9 | **The Linux download's pip scripts find the Python beside them**; every shipped file checked for the builder's home folder | 5256655 |
| 10 | **A missing picture or sound added later is seen at the next Run** (found in the clean-VM pass: saved runs reused the old build and its warnings) | 8a660c2 |

Not in 0.1.4 (later): the browser plan for games; the Kenney CC0 packs (ask the owner first). After 0.1.4: the
roadmap pillars, one release each, each with a plan the owner approves first (pillar 2, ESP32 and Arduino, next).

## 1. Before building

- [x] Each item tested alone, with proof (`bench/scripts/out/q*.txt`): item 1, 18 passed (10:37:23); items 2–4,
      31 passed (10:40:32); item 5, 5 passed (10:41:35); item 6, 12 passed (10:49:56); item 7, 18 passed
      (10:54:04); item 8, three runs of the probe's and the hidden game runs' tests, 11 passed each time
      (12:53:28, 12:53:44, 12:54:01).
- [x] Both full suites on 98f1d75 (items 1–7): Linux 2597 passed, 0 failed, 178 skipped (11:30:14); Windows,
      first run 2 failed (two hidden game runs past the probe's old 10 s of real time; alone 3 of 3 passed; kept
      as `bench/scripts/out/full-windows-run1-2failed.txt`), run again 2717 passed, 0 failed, 58 skipped
      (11:54:14). That failure led to item 8.
- [x] The owner approves the screenshots of the button and the Fix with AI question (2026-12-16); copies in
      `build/clean-machine/shots/release-0.1.4`.
- [x] The laptop is on mains power (BatteryStatus 2 in every timed run), and no model is loaded in LM Studio (its
      server wasn't answering).
- [x] Both full suites on 7c1b5ce (the version) and on 2870d89 (item 9 and the known limits): Windows 2719 and 2721
      passed, Linux 2599 and 2601, 0 failed each time. The builds from 2870d89 went to the clean VM, which found
      item 10 (`build/clean-machine/results-0.1.4-run1-2870d89`).
- [x] **Both full suites, one after the other, on 8a660c2** (`bench/scripts/runs/two_suites.sh`): Windows 2723
      passed, 0 failed, 58 skipped (`full-windows.txt`, 16:40:24; 0 changed files at the start and the end); Linux,
      a fresh clone, 2603 passed, 0 failed, 178 skipped (`clone_suite.txt`, 16:50:46).

## 2. Build (from the committed release branch, nothing changed)

- [x] Windows, from 8a660c2 with 0 changed files (`bench/scripts/out/build-windows-0.1.4.txt`): release and
      installer exit 0; "No secret keys"; "Nothing in the release names this computer's home folder", and 0 matches
      in the .exe and the .tar.xz. Installer 131,498,939 bytes, `7f031009…0c2d580ea6622`; .tar.xz 130,509,724 bytes,
      `754f98ff…553b37c62f`.
- [x] Linux, from 8a660c2 (WSL's 2058 "changed" files differ only in line endings), into `~/alankar-release-0.1.4`:
      exit 0; "No secret keys"; 7 of pip's commands made relocatable; nothing names the home folder, and 0 matches
      in the .tar.xz. 129,603,280 bytes, `5cd7b933…6641d0f32bc`.
- [x] Each package, unpacked into a fresh folder: `--version` says 0.1.4, `doctor --core` passes, a program runs;
      on Linux a pip script (`jsonschema`) runs from there (`check-windows-package.txt` 17:12:31,
      `check-linux-package.txt`).
- [x] The demos with the Windows release's launcher, on mains: 5 ran, 0 failed (`demos.txt`, 17:17:24, 8a660c2).
- [x] **The 3% check against master** (ac819b5, 0.1.3), on mains, fastest of 10, every output the same
      (`vs-master-10.txt`, 17:18:18, 8a660c2): sort +2.3%, matrices -1.3%, primes -3.5%, planets -0.6%, text -1.0%,
      files +0.2%.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

The driver is `bench/scripts/runs/clean/vm_studio_014.py`, run inside the VM by the installed Alankar's own Python,
in two parts: 'main' with 3D acceleration on, then 'nogl' with it off (the snapshot is left as it was). Results:
`build/clean-machine/results-0.1.4`; screenshots: `build/clean-machine/shots/release-0.1.4`.

The pass on 8a660c2's installer ran four times: the first two froze or started too soon (the VM froze after
`alankar install games`, as 0.1.3's third pass did; then the guest service was still starting, so the pass now
waits 2 more minutes); each kept in `build/clean-machine/results-0.1.4-run*`. The fourth, complete:

- [x] The installer's SHA-256 matches (`7f031009…`); installed in 126 s (exit 0); `alankar --version` says 0.1.4;
      doctor "Everything Alankar needs is here"; the demos 4 ran, 1 skipped (AI), 0 failed (`test-install.txt`,
      17:56:20).
- [x] `alankar install games` exit 0; the game hidden with 3D on: exit 0, no technical lines.
- [x] Studio: the plain words and the amber button; pressed: the three made; Run again: built again, no warning, no
      button (`driver-report-main.txt`, 18:02:33; shots 01–04).
- [x] Studio as a person uses it: Run, then Fix with AI (Ask AI off): the question box naming the three, Yes: the
      three made, no other window (shots 05–07).
- [x] With 3D acceleration off: from the command line, exit 1, starts with the message, no technical lines; with
      ALANKAR_GAME_LOG=1 they are shown; the message in Studio (`driver-report-nogl.txt`; shots 08–09).
- [x] Uninstall exit 0; nothing left but `.alankar`, as the known limits say (`test-uninstall.txt`, 18:04:24).
- [x] **The owner approves the screenshots.** (2026-12-16)

## 4. Sign (the owner, with the key on their USB drive)

- [x] The files to publish in `build/release-0.1.4/publish`, with `SHA256SUMS`: the three 0.1.4 files and the
      unchanged `alankar-0.4.1.vsix` (`c89b49fe…`, from 0.1.3's publish folder).
- [x] `python -m alankar.tools.release versions-add` adds 0.1.4 to a copy of the published `versions.toml`
      (0.1.3's versions-v2, the same as its downloaded copy), in `build/release-0.1.4/versions`: plain ASCII; the
      diff adds only 0.1.4's entry.
- [x] The owner signs the five files and `versions.toml` with minisign (key 3158CAE1E2DD2F8B); 6 `.minisig` files.
- [x] `python bench/scripts/runs/verify_release_signatures.py` on `publish` and the signed list; a changed copy
      refused: 6 verified, both changed copies refused, 0 problems (`verify-signatures-0.1.4.txt`, 19:09:53);
      `sha256sum -c SHA256SUMS` OK for all four files.
- [x] The secret-key scan (`python -m alankar.tools.secrets_check`) on the repository and every release folder:
      "No secret keys".

## 5. Publish

Each step with the owner's OK, asked separately.

- [x] The owner approves `docs/release/release-page-0.1.4-draft.md` (with the speed line reworded: "none slower
      by more than 3%").
- [x] Both full suites on the final commit, 85e9243 (two tests fixed after GitHub's first runs on c57be48 failed
      for reasons of their own): Windows 2723 passed, 0 failed, 58 skipped (18:21:53); Linux 2603 passed, 0
      failed, 178 skipped (18:45:00; its first run failed once, stray keys in the form test's window, and
      passed 3 of 3 alone: `clone_suite-85e9243-try1.txt`, `form-test-3x.txt`).
- [x] self-contained and master fast-forwarded to 85e9243, v0.1.4 moved there from c57be48 (only the tag
      force-pushed), pushed 2026-12-17 18:50; GitHub's three runs pass (50186842828, 50186843070, 50186846886:
      Windows 2094 passed, 687 skipped; Linux 2556 passed, 225 skipped; done by 00:19:53 UTC).
- [x] The release published with the approved notes and the 10 files (2026-12-18 01:13:26 UTC; the latest
      release); downloaded back: each file the same bytes as the publish folder, `sha256sum -c` OK for all four,
      five signatures verified and a changed copy refused (`release-0.1.4-downloaded.txt`, 20:13:51).
- [x] The list of versions replaced with `python -m alankar.tools.release versions-publish` (no gap), the signed
      list dated 2026-12-17 (re-signed by the owner after the date change; yesterday's pair kept in
      `versions/signed-2026-12-16`); the list there before was the one 0.1.4's was built from, and the new one only
      adds 0.1.4 (`versions-publish-0.1.4.txt`, 20:14:16); GitHub's copy verified, a changed copy refused
      (`verify-signatures-0.1.4-versions-live.txt`, 20:14:25). This PC's 0.1.3 install's `alankar upgrade
      --check` offers 0.1.4 (130.51 MB to download, 695.98 MB installed), exit 0, redirected and in a console
      window of its own (`build/release-0.1.4/upgrade-check-terminal.png`, 20:20:33).

## 6. After the release

- [x] docs/handoff.md updated.
- [ ] Claude Desktop's `alankar` entry still works after the owner upgrades (the connector check).

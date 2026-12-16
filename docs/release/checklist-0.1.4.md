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
| 10 | **A missing picture or sound added later is seen at the next Run** (found in the clean-VM pass: saved runs reused the old build and its warnings) | (this commit) |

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
- [ ] The laptop is on mains power, and no model is loaded in LM Studio (the owner, 2026-12-16).
- [ ] **Both full suites, one after the other, on the version commit** (`bench/scripts/runs/two_suites.sh`).

## 2. Build (from the committed release branch, nothing changed)

- [ ] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.4 bash bench/scripts/runs/win_release_build.sh`: release and
      installer exit 0; "No secret keys"; no home paths; sizes and SHA-256.
- [ ] Linux: `bench/scripts/runs/linux/build_release.sh` into `~/alankar-release-0.1.4`: exit 0, "No secret keys";
      size and SHA-256.
- [ ] Each package, unpacked into a fresh folder: `--version` says 0.1.4, `doctor --core` passes, a program runs.
- [ ] The demos with the Windows release's launcher, on mains.
- [ ] **The 3% check against master** (ac819b5, 0.1.3), on mains: the six core tasks, fastest of 10; every output
      the same.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

The driver is `bench/scripts/runs/clean/vm_studio_014.py`, run inside the VM by the installed Alankar's own Python,
in two parts: 'main' with 3D acceleration on, then 'nogl' with it off (the snapshot is left as it was). Results:
`build/clean-machine/results-0.1.4`; screenshots: `build/clean-machine/shots/release-0.1.4`.

- [ ] The installer's SHA-256 matches; installed (exit 0); `alankar --version` says 0.1.4; doctor; the demos.
- [ ] `alankar install games`; a game built and run hidden with 3D on, with no warning lines.
- [ ] Studio: a game with player.png, coin.png and jump.wav missing: the plain words and the amber button; the
      button pressed: the three made; Run again: no warning, no button.
- [ ] Studio as a person uses it: Run, then Fix with AI (Ask AI off): the question box, Yes: the three made, no AI
      asked.
- [ ] With 3D acceleration off: the game from the command line starts with "The game window couldn't be opened",
      without the GLFW/SYSTEM lines; with ALANKAR_GAME_LOG=1 they are shown; the message in Studio.
- [ ] Uninstall exit 0.
- [ ] **The owner approves the screenshots.**

## 4. Sign (the owner, with the key on their USB drive)

- [ ] The files to publish in `build/release-0.1.4/publish`, with `SHA256SUMS`: the three 0.1.4 files and the
      unchanged `alankar-0.4.1.vsix`.
- [ ] `python -m alankar.tools.release versions-add` adds 0.1.4 to a copy of the published `versions.toml`
      (plain ASCII); the diff adds only 0.1.4's entry.
- [ ] The owner signs the five files and `versions.toml` with minisign (key 3158CAE1E2DD2F8B).
- [ ] `python bench/scripts/runs/verify_release_signatures.py` on `publish` and the signed list; a changed copy
      refused.
- [ ] The secret-key scan (`python -m alankar.tools.secrets_check`) on the repository and every release folder.

## 5. Publish

Each step with the owner's OK, asked separately.

- [ ] The owner approves `docs/release/release-page-0.1.4-draft.md`.
- [ ] Both full suites on the final commit.
- [ ] self-contained and master fast-forwarded, tagged v0.1.4, pushed; GitHub's runs pass.
- [ ] The release published with the approved notes and the 10 files; downloaded back and checked.
- [ ] The list of versions replaced with `python -m alankar.tools.release versions-publish` (no gap); a 0.1.3
      install's `alankar upgrade --check` offers 0.1.4, redirected and in a terminal window.

## 6. After the release

- [ ] docs/handoff.md updated.
- [ ] Claude Desktop's `alankar` entry still works after the owner upgrades (the connector check).

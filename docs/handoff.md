# Handoff: where Alankar's work stands, and what comes next

Updated 2026-12-27 (0.1.5 released). Earlier handoffs: [Linux steps 4 and 5](handoff-linux.md) (finished and
merged).

## Now (2026-12-27): 0.1.5 released

**Where it stands.** Alankar 0.1.5 is published (GitHub release v0.1.5, the latest, 2026-12-27 07:19 UTC) and the
signed list of versions offers it: an installed 0.1.4's `alankar upgrade --check` offers 0.1.5. master,
self-contained and the tag v0.1.5 are at 6489e86, pushed; GitHub's three runs pass. Every step, with its proof, is
in [the checklist](release/checklist-0.1.5.md). The approved notes are
[the release page](release/release-page-0.1.5-draft.md) (without its first heading).

**Next:** pillar 2 (ESP32 and Arduino), then step 2b (Alankar for Unreal Engine), then step 3; the 0.1.6 list below.

**Left on this computer (not in the repository; ask before removing any):**
- `C:\dev\alankar\test-output` and `.pytest_cache`, made by an administrator session: only an elevated terminal
  can remove them (the suites now use `build/test-output-0.1.5`).
- `build/pt-*/test_secret_keys_are_found_*`: the secret-key test's own fake keys, left by old runs; the full
  secret scan of untracked files lists them (28), none real.
- In WSL: `~/alankar-clone` (Ubuntu) and `/home/tester/fs-check` (alankar-desk, the 0.1.5 release unpacked for
  the full-screen check). Ubuntu in WSL updates itself (unattended-upgrades): it did at 18:15 on 2026-12-26.
- `build/release-0.1.5/upgrade-check-terminal.png` shows the whole desktop, the owner's own windows too: keep it
  out of anything published.

## Before the release (2026-12-26, evening): 0.1.5 approved; the release steps next

**Where it stood.** Branch release-0.1.5 (local, not pushed; nothing merged). Master is still fa2f647. The
owner **approved the three screenshots** on 2026-12-26 and stopped the session so that the next one runs in a
normal (not administrator) terminal. The commits on top of master, oldest first:

- 49ca72e: the C bridge part (games_bridge.c, media_bridge.c).
- a555696: handoff steps 1 to 8 (pillar, patterns, reader, matcher, F11 through the runtime and translator,
  checker, browser and page CSS, AI rule and Orchard Catch resizable, tests, docs/reference made again).
- 77057c9: fixes the full suite found (the editor grammar made again; 'full' in test_patterns' GAME_SENTENCES)
  and a paragraph in docs/cookbook/make-a-game.md.
- a1e7f09: the handoff (waiting for approval).
- The commit after a1e7f09: this handoff (approved; what's next). Nothing else changed after 77057c9.

The working tree is clean apart from the untracked `.claude/commands/` (the owner's; leave it). The worktree
`build/master-worktree` (fa2f647) was there before this work; it isn't 0.1.5's.

**Next, in this order (each with its proof: file timestamp, the commit in the run's first line, counts):**
1. Check that the terminal is **not elevated** (`whoami /groups` shows Medium Mandatory Level, not High), the
   tree is clean and HEAD is the handoff commit on release-0.1.5.
2. Both full suites on that HEAD: Windows (`.venv/Scripts/python -m pytest tests -q -p no:cacheprovider`) and
   Linux (WSL, as in [Linux setup](handoff-linux.md); clone with `-b release-0.1.5`). The two administrator-only
   failures below must pass there; if either still fails, look at it before going on.
3. The 3% speed check, on mains power.
4. The version number, the build, and the clean-VM pass (as for 0.1.4: [the checklist](release/checklist-0.1.4.md)).
   Start docs/release/checklist-0.1.5.md and the release page draft.
5. The owner signs; verify the signatures and run the secret scan. Then, each only with the owner's OK: merge,
   tag v0.1.5, push, publish, `versions-publish`.
6. After 0.1.5: pillar 2 (ESP32 and Arduino), then step 2b (Alankar for Unreal Engine), then step 3.

**The 0.1.6 list (the owner, 2026-12-27):**
- `python -m alankar.tools.secrets_check PATH` must scan a single file properly (or refuse it) and print how many
  files it checked, so it can never say "No secret keys" after checking nothing. Found in 0.1.5's release: given
  a file, `check_folder` runs `rglob("*")` on it, which finds nothing, and the command still printed "No secret
  keys". (0.1.5's scan went through folders instead, with counts: bench/scripts/out/secret-scan-0.1.5-signed.txt.)

**What was found on the way (2026-12-26):**

- The new tests (test_games.py's "resizable and full-screen windows" part, test_ai_games.py): 11 window tests
  passed, and the browser one. A resize to 1600 by 1200 wasn't held to this screen's size (1707 by 1067 scaled).
- Pixel check by hand: coin_run's 120th frame built from master and from this branch is byte-for-byte the same
  PNG, hidden and shown.
- Full Windows suite on a555696: 3 failed, 2731 passed, 58 skipped, 1 error. Two were 0.1.5's and are fixed in
  77057c9 (passed when run again). The other two fail the same way on master in that session, which ran as
  **administrator**: `test_database.py::test_records_are_kept_in_postgresql` (initdb drops administrator rights
  and can't read the password file, whose permissions are Administrators only) and `test_studio.py::
  test_opened_with_no_program_it_asks_nothing_and_fits_the_screen` (sees no Studio window). Run the release
  suites from a terminal that isn't elevated.
- The screenshots (approved) are in `build\shots\release-0.1.5\`: 1-resized.png (1500 by 640, bars at the
  sides), 2-maximized.png, 3-full-screen.png (2560 by 1600, F11, borderless). They were made by a scratchpad
  script (coin_run made resizable, run shown, PrintWindow), not kept in the repo.
- Not tested in a real browser: full screen, and the mouse with bars (the Node runner has no page). Worth a
  look by hand in Edge or Chrome during the release steps (`alankar build for web game.alk` of a resizable game, then open its page).

## Earlier (2026-12-17, night): 0.1.5 under way on release-0.1.5 (local, not pushed)

The owner approved the 0.1.5 plan: resizable and full-screen game windows. The branch release-0.1.5 was made from
master (fa2f647), whose GitHub runs both passed. The owner stopped the work for the night. Everything so far is in
one work-in-progress commit. **Nothing has been built, compiled or tested yet.**

**Done (in the commit, untested):**
- `alankar/bridges/games/games_bridge.c`:
  - `alkg_begin(stop, folder, escape, f11)` takes a 4th value: whether F11 switches full screen. It is no when the
    program uses F11 itself.
  - `alkg_window(title, w, h, resizable)` takes a 4th value. A resizable window gets `FLAG_WINDOW_RESIZABLE` and a
    minimum size of 64 by 64.
  - The game's own size is kept in `game_width` and `game_height`. `alkg_screen_width` and `alkg_screen_height`
    now give that size, not the window's.
  - Each frame, `place_game()` compares the window with the game. If they differ, the frame is drawn on
    `frame_picture` (made once, at the game's size, by `make_picture()`). `end_frame` then shows it as big as fits,
    with black bars. If they match, drawing goes straight to the window, as before.
  - `offscreen` is now worked out per frame (`picture_wanted || scaled`).
  - Full screen: `alkg_full_screen(on)` asks for it, and F11 asks for it in `alkg_next_frame`. The change is made
    between frames by `change_full_screen()` (raylib's `ToggleBorderlessWindowed`).
  - `read_input` keeps the mouse in window pixels. `map_mouse()` works it back to game pixels. A press that starts
    on a black bar isn't a click.
  - Test hooks: `ALANKAR_GAME_WINDOW_SCREENSHOT=f` saves the whole window, bars included. The input script takes
    `window mouse x y` and `resize w h`. The header comment describes both.
- `alankar/bridges/media/media_bridge.c`: "as big as fits" uses the game's size (`alkg_screen_width`). Its own
  video window calls `alkg_window(..., 0)`.

**Next, in this order:**
1. `alankar/bridges/games/pillar.py`:
   - "window" takes `(Kind.TEXT, NUMBER, NUMBER, Kind.YES_NO)`.
   - Add `"full screen": Operation("full_screen", (Kind.YES_NO,), None, "switch to full screen")`.
   - Add `F11 = 300`.
   - Generalise `uses_escape` to `uses_key(sentences, key)`.
2. `alankar/patterns/core.patterns`:
   - In the 'game' block, add the `create a resizable game window ...` forms, with a `means:` line and an example.
   - Add a new block for `switch to full screen` and `leave full screen`.
   - Add that block to `alankar/tools/reference.py`'s games list.
3. `alankar/reader/games.py`:
   - `build_game_window` adds `YesNoLiteral(resizable)`.
   - Add a builder for full screen and put it in `BUILDERS`.
   - `alankar/reader/matcher.py`'s `_makes_game_window` must also match "create a resizable game window".
4. Wire up F11:
   - `alankar/runtime/games.py`: `alk_game_begin` takes a 3rd BOOL.
   - `alankar/translator/games.py` `game_begin` and `alankar/translator/translator.py` line ~139: pass
     `f11_toggles=not uses_key(..., F11)`.
5. `alankar/checker/games.py`: at build time, refuse `switch to full screen` or `leave full screen` in a program
   with no game window.
6. Browser:
   - `alankar/bridges/games/games_web.js`: `alkg_window` takes a 4th value; a resizable canvas fits the page;
     add `alkg_full_screen` (requestFullscreen only after a key press or click); the mouse is worked back allowing
     for `object-fit: contain` bars; F11 stays the browser's.
   - Check `alankar/backend/web.py`'s page CSS.
7. `alankar/ai/games.py`: the rules and one worked game using a resizable window, tested by
   `tests/test_ai_games.py`.
8. Tests:
   - a resize to 1600 by 1200 with bars in the right places;
   - the mouse worked back, and a press on a bar;
   - F11 switches full screen on and off, and a game that uses F11 keeps it;
   - an old program's frame is pixel-identical to master's;
   - the reader, the checker and the browser.
   - New game tests need an `opengl.has_33()` skip.
9. Build, fix whatever fails, then the three PrintWindow screenshots (resized, maximized, full screen) into
   `build\shots\release-0.1.5\`. Then **stop for the owner's approval** before the release steps: both suites,
   the 3% speed check on mains power, the clean VM, the release page and the signing.

## Earlier (2026-12-17): Alankar 0.1.4 was released

[The checklist](release/checklist-0.1.4.md) has each step with its proof.

- **Published** on 2026-12-18 at 01:13 UTC: tag v0.1.4 on 85e9243 (built from 8a660c2; only two
  tests and docs changed since), the 10 files downloaded back and checked, and the list of versions (dated
  2026-12-17) replaced with `versions-publish`. This PC's 0.1.3 install offers 0.1.4; it hasn't been upgraded
  (the owner's choice), so the connector check after upgrading is still open.
- **GitHub's first runs on c57be48 failed** on two tests, not on Alankar: the new missing-files button test needs
  a game that keeps running, which a runner without OpenGL 3.3 can't open (now skipped there, like the other game
  tests), and the encrypted-records test found "May" by chance in the random base64 (now it looks only outside
  the sealed parts). Fixed in 85e9243; the tag was moved there from c57be48 with the owner's OK (only the tag
  force-pushed). Lesson: a new game test whose game is in a constant isn't recognised by `tests/conftest.py`'s
  automatic no-OpenGL skip; give it its own `opengl.has_33()` check.
- **The first Linux suite on 85e9243** failed once in `test_automation.py`'s form test: eight stray "w" keys in its
  window (it opens on the owner's screen through WSL; keys pressed while it has focus land in it). It passed 3 of
  3 alone, and the whole suite again.
- **Next:** 0.1.5, resizable and full-screen game windows (approved and started; see above). Then pillar 2
  (ESP32 and Arduino), then the new step 2b, Alankar for Unreal Engine (in the roadmap), then step 3.

## Earlier (2026-12-16, evening): 0.1.4 built from 8a660c2, tested, waiting to be signed

Everything is in [the 0.1.4 checklist](release/checklist-0.1.4.md), each step with its proof; the release page
is [the draft](release/release-page-0.1.4-draft.md). Since the morning:

- Item 8 (9d8ef16): a hidden game test run may take 60 s of real time (6 times its game seconds); a game that
  hasn't finished is stopped and called stuck. Its tests 3 times: 11 passed each.
- The version (7c1b5ce); item 9 (5256655): the Linux release's pip scripts used to begin with the build folder's
  path (`/home/...`) in 0.1.0 to 0.1.3; now they find the Python beside them, and every shipped file is checked
  for the builder's home folder. The published 0.1.0 to 0.1.3 Linux archives are left as they are (the owner's
  decision; the 0.1.0 one holds only `python/bin/python-zig`, 6 lines, nothing sensitive), with a line in the
  known limits (2870d89).
- Item 10 (8a660c2), found by the clean VM: saved runs didn't count a game's pictures and sounds (only looked
  for, never opened), so after the button made them the next Run still warned; since 0.1.1. Now
  `saved_runs.looked_for` records them. The test suite turns saved runs off (`tests/conftest.py`), so only the
  new test in `test_saved_runs.py` and the VM catch this kind of bug.
- Both full suites on 8a660c2: Windows 2723/0/58, Linux 2603/0/178. Built, checked (no home folder anywhere,
  packages, demos, speed within 3%), and the clean-VM pass complete on the fourth try (one VM freeze after
  `install games`; once the guest service wasn't ready yet: the pass script now waits 2 more minutes).
- `build/release-0.1.4/publish`: the three 0.1.4 files, the unchanged vsix, SHA256SUMS;
  `build/release-0.1.4/versions/versions.toml`: the published list (versions-v2) plus 0.1.4.

Next: the owner signs; verify the signatures, the secret scan; then, each with the owner's OK: merge, tag v0.1.4,
push, publish, `versions-publish`. After that: pillar 2 (ESP32 and Arduino), plan first.

## Earlier (2026-12-16, morning): 0.1.4 under way on release-0.1.4 (local)

From master at ac819b5. The work is [the 0.1.4 list](#the-014-list), in the owner's order: items 1 to 5 (the small
ones), then 6 and 7. Merging, pushing and releasing only with the owner's OK; both full suites before any push.

All seven are committed (local only), each with its tests (outputs in `bench/scripts/out/q*.txt`):

| Item | Commit | Tests |
|---|---|---|
| 1. GLFW/SYSTEM lines held back before the no-OpenGL message (shown with ALANKAR_GAME_LOG=1) | e4e3eba | 18 passed, q1-glfw.txt, 10:37:23 |
| 2–4. upgrade's output survives any character; an honest 404 ("wasn't there just now", asked again after 5 and 15 s); `release versions-publish` swaps the list in with no gap | b1eab76 | 31 passed, q2-upgrade.txt, 10:40:32 |
| 5. the previews test checks against the whole screen | 6d168e6 | 5 passed, q5-screen.txt, 10:41:35 |
| 6. "player.png isn't in your game's folder; Alankar can make one for you", and an amber "Create the missing pictures and sounds" button in Studio's Output (per tab; stops a running game first) | b1c942f | 12 passed, q6-missing.txt, 10:49:56 |
| 7. Fix with AI asks first, when files are missing: Yes makes them (no AI asked, nothing sent), No goes on to the AI, Cancel does neither | 98f1d75 | 18 passed, q7-fix-missing.txt, 10:54:04 |

Both full suites on 98f1d75: Linux 2597 passed, 0 failed, 178 skipped (`clone_suite.txt`, 11:30:14; the 7 more
skips are the new Windows-only Studio tests). Windows, first run: 2 failed (kept in
`bench/scripts/out/full-windows-run1-2failed.txt`): two hidden 10-second game runs (`test_ai_fixer.py`'s blank
game, `ask-ai game-picture`) ran past the probe's 10 s of real time, early in the run (about 10:57); alone they
passed 3 times out of 3, about 4 s a run. Run again: 2717 passed, 0 failed, 58 skipped (`full-windows.txt`,
11:54:14). Worth watching: if it happens again, the probe's real-time limit (the game's seconds) is too tight on a
busy computer.

Still to do for 0.1.4: item 1 on a real computer without OpenGL 3.3 (the clean VM); the checklist, version bump,
builds, the owner's signing, and the release with `versions-publish`.

## Earlier (2026-12-16): Alankar 0.1.3 was released

- **The release:** https://github.com/hackingnuts-dev/alankar/releases/tag/v0.1.3, published 2026-12-15 23:47
  (Latest). Studio's debugger, the review of the AI's changes, pictures and videos in the AI, the tab ✕, LibTorch
  for the processor, and the fix for AI on a fresh Windows computer (broken in 0.1.0 to 0.1.2: no
  MSVCP140.dll; the notes recommend upgrading).
- **The files:** built from 8d00d4b; 10 assets, signed by the owner with key 3158CAE1E2DD2F8B. Downloaded back:
  identical, `sha256sum -c` OK, every signature verified, a changed copy refused.
- **The list of versions:** the release tagged `versions` holds the owner-signed list with 0.1.3 (stable,
  2026-12-14), re-signed 2026-12-16 00:04 so it is plain ASCII (its "✕" stopped 0.1.2's `upgrade --check` when
  the output was redirected); uploaded 00:05. 0.1.2's list and signature are kept in
  `build/release-0.1.3/versions-0.1.2-backup`. A fresh 0.1.2's `alankar upgrade --check` offers 0.1.3 (130.52 MB
  to download, 695.96 MB installed), redirected and in a terminal window.
- **The branches:** the tag v0.1.3 is e4e3d35. self-contained and master are at 2e6afcf (a tests-only fix: a game
  test skips itself on a computer without OpenGL 3.3 in any file, and a window the screen can't hold is skipped,
  saying why) plus the docs commit that records the release; GitHub's runs on 2e6afcf passed. release-0.1.3 is
  local only.
- **Proof:** [release/checklist-0.1.3.md](release/checklist-0.1.3.md), every step with times and counts.
- **This PC:** the owner upgraded the installed copy to 0.1.3 with `alankar upgrade` (2026-12-16; 0.1.2 kept for
  `--back`). Claude Desktop's `alankar` entry runs that installed `alankar.cmd`, so it needed no change (the config
  untouched, last changed 2026-12-11). The connector check against it, `bench/scripts/runs/mcp_release_check.py`:
  server alankar 0.1.3, 11 passed, 0 failed, the person asked 2 times (2026-12-16 00:08:53).

## Where we stopped (2026-12-16, about 00:10): 0.1.3 done; 0.1.4 next time

- **Branches:** master, self-contained and release-0.1.3 at ac819b5 (pushed: master and self-contained); the tag
  v0.1.3 on e4e3d35.
- **Release folders kept** (git-ignored): `build/release-0.1.3` (publish, downloaded, versions, versions-signed,
  versions-v2 and its download, versions-0.1.2-backup, upgrade-check-0.1.2). The older test builds
  `build/release-0.1.3-43cbb61` and `build/release-0.1.3-4b44d03` were deleted (the owner's OK, 2026-12-16).
- **Next time:** start 0.1.4 from the list below, in the owner's order. Before any change, a branch from master
  (release-0.1.4); both full suites before any push; each commit, merge, push and publish with the owner's OK.

## Earlier (2026-12-14, afternoon): 0.1.3 under way on release-0.1.3

The owner's order for 0.1.3: the tab ✕, pictures and videos in the AI, the review of the AI's changes, then the
debugger, then the rest of the 0.1.3 list (below). Each commit only with the owner's OK; both full suites before
any push.

- **c4c4f33: a ✕ on every Studio tab** (highlighted under the mouse), Close tab and Close other tabs in the File
  menu and a tab's right-click menu; a changed program still asks first.
- **8c20f27: pictures and short videos in Ask AI and Fix with AI** (`studio/windows/pictures.c`,
  `alankar/ai/pictures.py`): paste, drop or "Add picture or video"; a video's key frames (up to four); previews
  with a ✕; sized to the model's limit and counted in the cost; a model that can't see is named in red with ones
  that can, and sent nothing; Fix with AI's "Include what the game showed". Tried for real with Qwen3-VL-8B-Instruct
  (lmstudio-community, Q4_K_M, its SHA-256s matched Hugging Face's: `43e5606b...59d09a0` and the F16 mmproj
  `30cc93c7...2bb5ada`) on a copy of the owner's run-and-gun game: it described the screenshot rightly, and Fix
  with AI made the score bigger and yellow in one try. It also enlarged a line it wasn't asked to, which is why
  the review below came next. The model was loaded only for the test and unloaded after.
- **9df8b41: a website whose port is taken** names the program holding it (Windows) and a port that is free;
  `alankar demos` checks the website demo's port first and runs it on a free one if needed. Tested with a
  stand-in program that holds a port (`tests/conftest.py`). **Both full suites passed on 9df8b41:** Windows
  13:23:34, 2681 passed, 0 failed, 58 skipped; Linux 13:33:52, 2581 passed, 0 failed, 158 skipped.
- **The review of the AI's changes** (`studio/windows/review.c`): what Ask AI or Fix with AI sends back opens
  first as a diff (each change a ticked row; red lines out, green lines in, two around each), then Apply all,
  Apply selected or Reject; Ctrl+Z undoes it. An answer for a tab not shown waits for that tab. The AI is told to
  change only what was asked (`fixer.ONLY_WHAT_IS_ASKED`, and the writer's fixing rounds). Tests: the three
  choices, an empty editor, the window at 100, 150 and 300% on the screen, and a tab in the background (a test
  script's new `ai-answer` line). Screenshots in `build/review-shots`.
- **The owner's no-heredoc rule is now a check:** a Claude Code hook (`.claude/settings.local.json`, not
  committed, kept out of git by `.git/info/exclude`) blocks any command that writes a file through a heredoc or
  here-string; a heredoc may only feed a read-only inline script. Edits go through Edit or Write.
- **The debugger in Studio** (item 1 of the 0.1.3 list; `studio/windows/debugger.c`,
  `alankar/debugger/explain.py`, `alankar debug --studio`): Debug (Ctrl+F5), breakpoints by clicking a line number
  or F9 (red dots, per tab, moved with their lines), Step (F10), Continue (F5), Stop (Shift+F5); the paused line
  yellow; the Debug panel beside the Output with each line explained in plain English and every name's value, a
  changed one in green with what it was; the code read-only while debugged; a mistake offers Fix with AI. It
  reuses the runtime's protocol mode (the one VS Code's adapter speaks). Tests: `tests/test_studio.py` (the whole
  path through a test script, a mistake, tabs, breakpoints moving) and `tests/test_debugger.py` (explanations, the
  `--studio` protocol). Screenshot: `build/debug-shots/debugger-paused.png`.
- **c1eddae: the review and the debugger**, committed as a local save point with the owner's OK.
- **No OpenGL 3.3: a game says what is missing and what to do** (`games_bridge.c`'s `no_opengl`): which OpenGL the
  driver offers (asked through WGL, as GLFW does) and what to do (the card maker's driver; 3D acceleration in a
  virtual machine; not over Remote Desktop). GLFW's own lines are kept out unless ALANKAR_GAME_LOG is set.
  `alankar doctor` names the OpenGL the driver offers (`alankar/tools/opengl.py`, which the tests use too). A test
  sets ALANKAR_GAME_TEST_OPENGL ("1.1|GDI Generic") to see the message on any computer.
- **The QEMU serial-port race is fixed** (`alankar/tools/qemu.py`): Alankar listens first and QEMU connects to it,
  so no port is found free and then lost. The bare-metal tests passed (56), and the test that failed once passed
  20 times in a row (14:41:42 to 15:12:59, `build/qemu-repeat.txt`).
- **LibTorch for the processor on Windows** (`[libtorch_cpu]` in ai.toml, pinned with the owner's OK on
  2026-12-14: 201,827,583 bytes, SHA-256 `ef17dc3b...0db2c68`, 9,478 entries checked): `alankar install ai`
  chooses it without an NVIDIA card, `ai-for-processor` anywhere; with both installed the NVIDIA one is used. The
  bridge links CUDA's libraries only with that one; a release prebuilds the bridge for both, so the computer
  making a release needs both installed. The AI tests passed with each (processor: 26 passed, 1 skipped; NVIDIA:
  27 passed).
- **b4c5d1b** holds the three above. Then the version commit: 0.1.3 (pyproject.toml, `__init__`, the installer,
  the bug form, the README's downloads); doctor names LibTorch built for the processor on a computer without an
  NVIDIA card (no more "coming in 0.1.3"); known limits; `docs/release/checklist-0.1.3.md`; the release page draft
  `docs/release/release-page-0.1.3-draft.md`; the clean-VM driver `bench/scripts/runs/clean/vm_studio_013.py`.
- **Next:** both full suites on the version commit, the installer, the clean-VM pass (with `alankar install ai`
  there, which should choose the processor build), the release page draft with the numbers filled in. Then the
  browser plan and the Kenney packs (ask first). The checklist has every step.

## Earlier (2026-12-14): Alankar 0.1.2 was released

- **The release:** https://github.com/hackingnuts-dev/alankar/releases/tag/v0.1.2, published 2026-12-13 16:44
  (Latest). Tabs in Studio, Fix with AI, the smarter AI for games, built-in sounds and pictures, the Answer box.
- **The files:** built from e71766a; 10 assets (the installer, both .tar.xz, the unchanged 0.4.1 .vsix,
  `SHA256SUMS` and five `.minisig`), signed by the owner with key 3158CAE1E2DD2F8B. Downloaded back: identical,
  `sha256sum -c` OK, every signature verified, a changed copy refused.
- **The list of versions:** the release tagged `versions` holds the owner-signed list with 0.1.2 (stable,
  2026-12-13), uploaded 2026-12-14 08:32; the 0.1.1 list and signature are kept in
  `build/release-0.1.2/versions-backup-0.1.1`. A fresh 0.1.1 copy's `alankar upgrade --check` offers 0.1.2 (130.50 MB
  to download, 695.27 MB installed).
- **The branches:** the tag v0.1.2 is 7a8b879. self-contained and master are at 98edc1d (GitHub's Windows runner
  can't open a game window or show the popups at 175 and 200%: those tests skip there, saying why) plus the docs
  commit that records the release; GitHub's runs on 98edc1d passed. release-0.1.2 is local only.
- **Proof:** [release/checklist-0.1.2.md](release/checklist-0.1.2.md), every step with times and counts.
- **Not done, ask the owner first:** upgrading the 0.1.1 install on this PC, and pointing Claude Desktop's
  `alankar` entry at 0.1.2. Next: the 0.1.3 list, below.

## Where we stopped (2026-12-13, about 01:00, before the release): the laptop was shut down

- **Nothing was running when it stopped:** the release chain (builds, checks, the 3% check, the clean-VM pass) had
  finished at 00:43, every step passed; the VM `alankar-clean-win11` was powered off (its snapshot `clean-windows`
  unchanged); no VirtualBox, Studio, test or game process was left; no model was loaded in LM Studio. Nothing is
  half-finished.
- **The branch:** release-0.1.2, local only, nothing pushed, merged or released. Its last commits: ced4eeb (the
  checklist ticked, the release page draft, the clean-VM driver `bench/scripts/runs/clean/vm_studio_012.py`),
  e71766a (the owner's three fixes, below), 37734dc (the version 0.1.2, the changelog). The working copy is clean
  except `.claude/commands/` (never committed).
- **The owner's three fixes (e71766a), asked after the first VM pass:** (1) hidden game frames came out black in
  the VM: the capture read the window's own pixels and got every byte 0 (the game was drawing). Now a hidden
  window's frames, and the new drawing check, are drawn on a picture first and read from it; `alankar probe`, and
  so Fix with AI's test run, fails a game that draws nothing (one colour all over). (2) The Fix with AI and Ask AI
  windows fit their text at 100 to 200% (a test measures them at five scalings). (3) The VM driver turns Windows'
  Sticky Keys shortcut off in the VM.
- **What is proved, at e71766a** (every number in [release/checklist-0.1.2.md](release/checklist-0.1.2.md)): both
  full suites (Windows 2658 passed, Linux 2565 passed, 0 failed); the Windows installer and both .tar.xz built
  (`build/release-0.1.2/dist`; Linux in WSL at `~/alankar-release-0.1.2b`); each package checked; demos 5 ran; the
  MCP check 11 passed; the 3% check (the slowest +2.1%); the clean-VM pass, every step, screenshots in
  `build/clean-machine/shots/release-0.1.2`, the dialog at each scaling in `build/dpi-shots`. The release page
  draft ([release/release-page-0.1.2-draft.md](release/release-page-0.1.2-draft.md)) is approved by the owner.

**The next day's steps (all done 2026-12-13 and 14):**
1. **Ask the owner to approve the screenshots** (the one open box in the checklist's step 3). Nothing needs to be
   rerun first: the built files in `build/release-0.1.2/dist` and `~/alankar-release-0.1.2b` are the tested ones
   (SHA-256s in the checklist). Check they are still there and still match: `sha256sum` on each.
2. If the owner wants anything changed, change it, commit, and then rerun everything from step 1 of the checklist
   on the new commit: both suites (`bench/scripts/runs/two_suites.sh`), then the builds, package checks, demos,
   MCP check, 3% check and VM pass, one after another (each with a time limit; mains power; no model loaded).
   The script used for that run was a scratch one (`release-chain.sh`); its steps are the checklist's step 2 and
   `vm-pass-012.sh` (also scratch): rewrite them from the checklist if the scratch folder is gone.
3. Then step 4 of the checklist (the owner signs with the key on their USB drive), and step 5 (merge, tag, push,
   publish), **each only with the owner's OK, asked separately.**
4. Watch for, in a VM pass: VirtualBox's guest control once hung during `doctor`, and its stuck `VBoxManage.exe`
   (left when `timeout` stopped the shell, not the program) kept the next start from working; stop only those
   leftover processes, by their ids, then run the pass again.

## Earlier (2026-12-11, evening): Alankar 0.1.1 was released

- **The release:** https://github.com/hackingnuts-dev/alankar/releases/tag/v0.1.1, published 2026-12-11 18:05
  (Latest). Studio, Ask AI with the short guide for a model on this computer, the AI connector (`alankar mcp`),
  the logo and Start-menu shortcuts, friendlier upgrade messages, the HTTPS fix for a new Windows computer, and
  doctor's plain LibTorch line without an NVIDIA card.
- **The files:** built from 234b26e; 10 assets (the installer, both .tar.xz, the 0.4.1 .vsix, `SHA256SUMS` and
  five `.minisig`), signed by the owner with key 3158CAE1E2DD2F8B. Downloaded back: identical, `sha256sum -c` OK,
  every signature verified by Alankar's own check and a changed copy refused.
- **The list of versions:** the release tagged `versions` holds the owner-signed list with 0.1.1 (stable,
  2026-12-11), uploaded 18:12; the 0.1.0 list and signature are kept in `build/release-0.1.1/versions-backup-0.1.0`.
  A fresh 0.1.0 copy's `alankar upgrade --check` offers 0.1.1 (130.41 MB to download, 695.16 MB installed).
- **The branches:** the tag v0.1.1 is f7d9d86. self-contained, master and release-0.1.1 are at e19c0d8, which adds
  only a test fix: GitHub's Windows computer is slow enough that the sandbox test's page (in
  `tests/test_ai_tools.py`) stopped waiting before the program visited it; the page now waits as long as the tests
  take. GitHub's runs on e19c0d8 passed (Linux and Windows, for both branches); the tag's own run, on f7d9d86,
  failed only on that test. The `mcp` branch on GitHub (f0315c1) is merged through master and can stay or go, as
  the owner chooses.
- **Proof:** [release/checklist-0.1.1.md](release/checklist-0.1.1.md) (every step, with times and counts); the
  suites' copies in `bench/scripts/out/full-windows-*.txt` and `bench/scripts/runs/linux/clone_suite-*.txt`.
- **After the release (done, with the owner's OK):** the owner installed 0.1.1 on this PC; Claude Desktop's
  `alankar` entry runs the installed copy (18:25; the old config is backed up beside it, as
  `claude_desktop_config.before-0.1.1-20261211-182500.json`), and the connector check against it passed (11 passed,
  0 failed). The owner then tried it in Claude Desktop: it wrote a program that adds 1 to 10, asked before running
  it, and ran it. So the connector is now tried with Claude Code and Claude Desktop; VS Code and Codex are still
  to try. `build/studio-wt` is deleted; `build/mcp-preview` is no longer used (ask before deleting it). The `mcp`
  branch on GitHub stays for now.

## The 0.1.2 list (the owner's split, 2026-12-12; released 2026-12-13)

The main test is the owner's run-and-gun game (`.scratch/contra.alk`, gitignored: never edited, copies in `build/`;
committed tests and examples use original names only). The producer-consumer program is `.scratch/add_1_to_10.alk`
(an old name), used as it is. Show the owner the game running when 0.1.2's items are done.

1. **Missing assets.** Done (6f26b7f, bf5861b): a missing sound or picture warns and the game goes on (magenta
   square, silence); a built-in library of 6 sounds and 6 pictures made by code, each SHA-256 pinned;
   `alankar assets` (list, make, missing) and Studio's Run > Create placeholders. Found on the way: the letter keys
   (97 to 122, raylib's are 65 to 90) and a game's output lost by `alankar run`; both fixed.
   Then (the owner, 2026-12-12) redrawn and remade to look and sound better, still by code, same sizes: 7 sounds
   (powerup added) and 9 pictures (background 960 by 540, explosion, powerup added), with outlines and shading.
   PNGs use Alankar's own small deflate (fixed codes; the same bytes with any zlib): the background is 24.7 KB.
   The pins match on Windows and Linux. The owner's run-and-gun game, on a copy with them, is in
   `build/contra-art` (recording.mp4). The Kenney CC0 packs: later, and ask first.
2. **Fix with AI** in Studio (AI > Fix this program with AI): the whole program, the checker's mistakes, a test
   run's problems and Studio's last output, the files in its folder and what the person expected; repeated until
   the checker passes and it runs 10 s without a problem (a game hidden), each try shown; Ctrl+Z undoes it. The
   dialog says each try is test-run, with a box to untick (then nothing runs). Ask AI's other rules stand. Tests:
   the fake AI server only, no paid call.
3. **The smarter AI:** a games section in the full and short guides with working, tested examples (sprites,
   movement, shooting, collisions, enemies, score, sounds, levels); the AI is told the project's files and the
   built-in assets; the short guide for Claude and OpenRouter too, measured first (free: sizes and the local
   benchmark), no paid call without the owner's OK.
4. **The Answer box.** Done (c8bd7d3): a question puts the cursor in the Answer box, highlighted, and waits.
   Still to check: a question asked inside "do these at the same time".
5. **Tabs in Studio** (added 2026-12-12): a tab bar with "+", Ctrl+T or Ctrl+N; File > Open and a double-clicked
   .alk open a tab in the open Studio (one window); each tab has its own file, Output panel and run (F5: the current
   tab); Ctrl+W closes (asking to save), a dot shows unsaved changes, Ctrl+Tab and Ctrl+Shift+Tab switch, a
   middle-click closes, a drag reorders; the open tabs come back when Studio is opened again; Ask AI and Fix with
   AI work on the current tab. Studio still starts in under 2 s and stays light on memory (measured before and
   after). Tested with the game and the producer-consumer program in two tabs, with screenshots. If it doesn't fit
   in 0.1.2's time, tell the owner and put it first in 0.1.3.
6. At the end: both full suites, the 3% speed check on mains power, the clean VM, a release-page draft; merge,
   push and release only with the owner's OK, each asked separately.

Not yet placed (ask the owner): "Package as a Windows game", and the AI benchmark's run-and-gun task (pass: it
builds, runs 30 s, the player moves and shoots, enemies appear, the score changes).

## The 0.1.3 list

Done first, at the owner's word (see Now, above): the tab ✕, pictures and videos in the AI, a taken port named,
and the review of the AI's changes. Items 1, 2, 5 and 6 are done too (see Now, above); 3 and 4 wait.

1. **A beginner-friendly debugger in Studio:** breakpoints by clicking a line number, Debug, Step, Continue and
   Stop, every variable's value, and plain-English explanations at each step; reusing the runtime's debug mode;
   a mistake found while debugging offers "Fix with AI".
2. **LibTorch's processor build on Windows**, for a computer without an NVIDIA card; `alankar install ai` chooses
   it. The owner said yes to downloading `libtorch-win-shared-with-deps-2.12.1+cpu.zip` (201,827,583 bytes,
   BSD-3-Clause) then; show its SHA-256 before pinning it (PyTorch publishes none).
3. **The browser plan** for games.
4. Ask before downloading the Kenney CC0 packs.
5. **Fix: the QEMU serial-port race** (the owner, 2026-12-13; details in Fix later, below).
6. **A friendly message when a computer has no OpenGL 3.3** (the owner, 2026-12-13): a game says what's missing
   and what to do, instead of GLFW's "WGL: The driver does not appear to support OpenGL" (seen on GitHub's Windows
   runner, 2026-12-13). Today `alankar probe` adds "this computer's graphics card needs OpenGL 3.3." after it.

Also waiting (from the 0.1.1 list): the flaky Linux form test (Fix later, below); Ask AI's benchmark on
DeepSeek-R1-8B and QwQ-32B, when the owner says so; the connector with VS Code and Codex and a program with a
window in the sandbox; an Inno Setup AppMutex (a suggestion).

## The 0.1.4 list

On the local branch release-0.1.4 (from master at ac819b5, 2026-12-16). The owner's order: the small items first
(1 to 5), then 6 and 7. Each tested with proof; screenshots of the new button and message for the owner.

1. **Hide the two technical lines before the friendly no-OpenGL message** (the owner, 2026-12-14): raylib's
   "GLFW: Failed to initialize Window" and "SYSTEM: Failed to initialize platform" come first, in Studio and in a
   terminal (seen in the 0.1.3 clean-VM pass, shot 11). Not in 0.1.3: no rebuild for it.
2. **`alankar upgrade`'s output survives any character** (the owner, 2026-12-15): with its output redirected (a
   file, a pipe, a script), Python on Windows writes cp1252, and 0.1.2's `upgrade --check` stopped with
   "UnicodeEncodeError: 'charmap' codec can't encode character '✕'" on the 0.1.3 list's "a ✕ on every Studio
   tab" (exit 1; in a terminal window it worked). The live list was re-signed without it (plain ASCII), but
   installed versions read whatever the list says, so upgrade should write what the output can't show some other
   way instead of stopping; and a test with a list that has such characters, output redirected.
3. **The 404 message** (the owner, 2026-12-15): when the list's address answers 404 (for a few seconds while the
   `versions` release's files are replaced), `upgrade --check` says "Couldn't check for updates: no internet
   connection?". A 404 isn't a missing connection: say the list couldn't be found just now and to try again in a
   minute, and keep "no internet connection?" for when nothing answers.
4. **Uploading the version list without a gap** (the owner, 2026-12-16): `gh release upload --clobber` deletes
   each old file before uploading the new one, so for a few seconds `versions.toml` answers 404, or the new list
   can meet the old signature. Upload the new pair under other names first, then swap them in (the gap down to
   the rename); and `alankar upgrade` tries again after a short pause on a 404 or a list whose signature doesn't
   match, before saying anything. A script for the swap, so it is done the same way each time.
5. **The previews test's screen check** (the owner, 2026-12-15): `_skip_if_the_screen_can_t_hold` in
   `tests/test_studio_ask_ai.py` compares with the work area, so on GitHub's 1024 by 768 runner
   `test_the_previews_show_what_will_be_sent_and_each_cross_removes_one[ask]` (737 pixels at 150%; the work area is
   720) is skipped, though it passed there before: that test only checks everything is inside the popup, and
   Windows lets a popup be as tall as the whole screen. Compare with the whole screen for the previews test, and keep
   the work area for the review window (its test checks it is within the work area).
6. **A game's missing pictures and sounds: a button and plain words** (the owner, 2026-12-16). Today the game says once per
   file, on stderr (`missing_file` in `alankar/bridges/games/games_bridge.c`): 'Warning: I can't find the picture
   "player.png" (not in the folder the game runs in, next to the game, or in ...), so the game carries on without
   it. Put the file there, or make a placeholder: alankar assets make "player.png" (in Alankar Studio: Run > Create
   placeholders).' Already there to build on: `alankar assets missing PROGRAM` (a placeholder for each picture and
   sound the program names that isn't there, `alankar/assets/__init__.py`) and Studio's Run > Create placeholders.
   - **A button in Studio's Output:** when a run says a picture or sound is missing, the Output shows a clear
     button, "Create the missing pictures and sounds", instead of only the warning lines; it makes them (as Run >
     Create placeholders does) and says which files it made and where.
   - **Plain words:** the warning says, for example, "player.png isn't in your game's folder; Alankar can make one
     for you", then how (the button in Studio; `alankar assets missing game.alk` in a terminal). Where it looked can
     follow, shorter.
   Test with a game whose sprites (and a sound) are missing: the warning's words; the button appears, makes the
   files, and the next run has no warning and draws them; a game with nothing missing shows no button.
   Screenshots of the button and the message for the owner.
7. **Fix with AI notices missing pictures and sounds** (the owner, 2026-12-16): when the only problems are missing
   pictures or sounds, Fix with AI offers to create placeholders instead of sending the request to the AI: no AI
   call, no cost, nothing sent. (With other mistakes too, it says the files are missing and offers the
   placeholders first.) Test: the placeholders are made and the stand-in AI receives no request at all.

Later, not in the owner's 0.1.4 order: from the 0.1.3 list, the browser plan for games, and the Kenney CC0 packs
(ask before downloading).

**After 0.1.4 is released** (the owner, 2026-12-16): the remaining pillars of `docs/plan-roadmap-2027.md`, one
at a time, in its order: pillar 2 (ESP32 and Arduino boards) first, then 3, 6, 8, 9 and so on. For each, first a
short plan for the owner (what it adds, examples in plain English, any hardware to buy, any downloads with size,
licence and SHA-256, a time estimate), and nothing built before the owner's OK. Each pillar is its own release
(0.2.0, 0.3.0, ...).

## Fix later

- **The QEMU serial-port race (fixed in 0.1.3, see "0.1.3 under way"; kept here for the record):** `tests/test_bare_metal.py::
  test_every_parity_program_that_builds_shows_what_it_shows_on_windows` failed once in the Windows full suite on
  7a8b879 (2026-12-13, 14:03; 2657 passed, 1 failed, 58 skipped; kept in
  `build/full-windows-7a8b879-run1-qemu-port.txt`): QEMU said "-serial tcp:127.0.0.1:50939,server=on,wait=on:
  Failed to find an available port". `alankar/tools/qemu.py`'s `_free_port` binds port 0, reads the number and
  lets it go; QEMU binds it later, and with the test's four QEMUs started at once (a thread pool of 4) something
  else can take the port in between. The port wasn't in Windows' reserved ranges. It passed alone (14:05:17) and in
  the full rerun (14:26:10: 2658 passed, 0 failed). To do: let QEMU choose (or retry with a new port when QEMU
  stops with "Failed to find an available port"), then run the test many times in a row.
- **A Linux test that failed once (flaky):** `tests/test_automation.py::test_a_form_is_read_filled_in_and_sent`,
  in the first Linux full suite on 59425d5 (2026-12-11, 10:00:14; 2426 passed, 1 failed, 130 skipped). "fill in
  form" left the Name and City boxes empty, so the form sent `||Line one\nline two|1`:
  ```
  tests/test_automation.py:239: AssertionError
  assert '||Line one\nline two|1' == 'Asha Rao|पुणे|Line one\nline two|1'
  ```
  The other checks in the test passed (the title, the controls, "42.50" and "पुणे" shown, typing into Notes,
  the tick box). It passed 5 times out of 5 alone on the Linux clone (10:02:02 to 10:02:12) and in the full Linux
  rerun (10:11:51: 2427 passed, 0 failed, 130 skipped). Probably "fill in form" runs before the test form's boxes
  are ready to take text. To do: make "fill in form" wait until each box accepts text, or check what it wrote and
  try again, then run the test many times in a row on Linux.
  It failed again in the Linux full suite on b4c5d1b (2026-12-14 16:20:47; 2591 passed, 1 failed, 171 skipped;
  kept in `bench/scripts/runs/linux/clone_suite-b4c5d1b-run1-form.txt`), differently: the Name box had "and there
  also" ahead of "Asha Rao". No test types that text, so it was most likely the owner's own typing on the Windows
  desktop, reaching the form's WSLg window while it had the focus (the earlier empty boxes may be the same: keys
  or focus taken by the desktop). It passed 5 of 5 alone, each on a fresh clone (16:23:59 to 16:30:39). Worth
  trying: run the Linux suite's window tests on a desktop of their own (Xvfb or a nested Weston), so nothing typed
  on Windows can reach them.

## Where we stopped (2026-12-10, afternoon): self-contained pushed up to d642899

**The branch:** self-contained, in the main checkout `C:\dev\alankar`, is pushed with:
- fb6a360: Studio shows build and run times apart ("Built in 0.40 s · Ran in 1.03 s"); its output wraps; the
  installer's Finish page has a ticked "Launch Alankar Studio" box; `alankar run` builds as `alankar demos` does
  (optimise=3, for this computer).
- 53c8bea: Studio repaints the code and the output when the window is resized (the leftover pieces at the right
  edge when it was snapped to half the screen).
- 9f2e8e4: every `rm` through a variable in bench/scripts uses `"${NAME:?}"`, so an empty variable stops the
  script instead of deleting from the wrong place (the owner's rule, 2026-12-10).
- d642899: `alankar run` (and so Studio's Run) keeps what it built in `~/.alankar/cache/runs`
  (alankar/saved_runs.py). It is reused only when the program's text and place, Alankar's version and files, the
  build settings, this computer's processor and every file the program uses are exactly as they were; anything
  different is built again; a missing or damaged one is quietly built again. At most 200 MB
  (`ALANKAR_RUN_CACHE_MB`), least recently run first out; `alankar clear-runs` deletes them. A program that needs
  DLLs beside it is built each time. tests/test_saved_runs.py: 17 tests.

Nothing is merged into master or released. mcp (f09d6bc) is still unpushed and unmerged: merge only when 0.1.1 is
ready to release, after the full suites pass and the owner approves the Studio screenshots. Keep `build/studio-wt`
until 0.1.1 is released (the owner, 2026-12-10), and `build/mcp-preview` always.

**Both full suites, each commit on its own:**

| Commit | Windows (bench/scripts/out/full-windows-COMMIT.txt) | Linux (bench/scripts/runs/linux/clone_suite-COMMIT.txt) |
|---|---|---|
| fb6a360 | 11:47:28: 2432 passed, 0 failed, 58 skipped, exit 0 | 11:47:28: 2368 passed, 0 failed, 122 skipped, exit 0 |
| 53c8bea | 12:17:38: 2432 passed, 0 failed, 58 skipped, exit 0 | 12:17:38: 2368 passed, 0 failed, 122 skipped, exit 0 |
| d642899 | 13:41:52: 2449 passed, 0 failed, 58 skipped, exit 0 | 13:54:40: 2384 passed, 0 failed, 123 skipped, exit 0 |

Each file's first line names its commit; the Windows runs had 0 changed files at the start and the end. The
d642899 Windows run took 36.6 min (the others about 19); the same 85 tests timed back to back on 53c8bea and
d642899 took 23.5/21.9 s and 20.5/20.8 s, so the change isn't the cause (the PC was busier; it was on mains power).

**Clean VM, installer from 53c8bea** (SHA-256 974fe32c; every key pressed only once its window was showing):
- `test-install.txt` (11:12:51): installer exit 0 in 84 s; desktop shortcut and `.alk` type there; 641 MB; the
  demos: 4 ran, 1 skipped, 0 failed. `test-uninstall.txt` (11:16:01): exit 0, nothing left but `.alankar`.
- Screenshots in `build/clean-machine/shots/studio-3/`: 1-finish-page-launch-box, 2-studio-launched-by-finish,
  3-speed-demo-run-1 and 4-speed-demo-run-2 (build and run times apart), 5-long-mistake-full-width and
  6-long-mistake-snapped-half (the output wraps; no leftover pieces).

**Clean VM, installer from d642899** (SHA-256 49856270; built 12:18:06 to 12:47:19, both steps exit 0):
- `test-install.txt` (12:59:06): installer exit 0; `.alk` type there; 634 MB; the demos: 4 ran, 1 skipped, 0
  failed. (No desktop shortcut: this install was silent, and the box is unticked by default.)
- `speed-check-saved.txt` (13:00:14), `alankar run speed.alk` from the command line: the first run built in
  24.4 s (just after the VM started) and ran in 1.0 s; the next four were ready in 0.03 to 0.06 s and ran in 0.17
  to 0.20 s. `alankar clear-runs` deleted 2 saved programs; the next run was built again and showed 148933.
- **Studio's Run, the speed demo** (`build/clean-machine/shots/studio-4/`):

  | Run | Built | Ran | Together |
  |---|---|---|---|
  | 1st (built and saved) | 0.72 s | 1.49 s | 2.21 s |
  | 2nd (the saved program) | 0.04 s | 0.18 s | 0.22 s |
  | 3rd | 0.03 s | 0.15 s | 0.18 s |
  | after an edit (built again) | 0.70 s | 1.09 s | 1.79 s |
  | the edited one again | 0.04 s | 0.19 s | 0.23 s |
  | before d642899 (53c8bea, a 2nd run) | 0.43 s | 0.47 s | 0.90 s |

  From the second run on, about 10 times faster than the first, and 4 to 5 times faster than a second run was.
- `test-uninstall.txt` (13:04:51): exit 0, nothing left but `.alankar`. The VM was shut down (13:05:03).

**Next:** Ask AI in Studio (planned only, not to be built yet); Studio for Linux; LibTorch's CPU build for 0.1.1.

## Where we stopped (2026-12-10, 00:06): the PC was shut down

**The branches:**
- **self-contained** (the 0.1.1 work), in the worktree `build/studio-wt`: local commits f4d099e (Alankar Studio)
  and 362ebf3 (two fixes found on the clean VM, and [plan-studio.md](plan-studio.md)), plus the commit with this
  handoff and the Ask AI plan. **Not pushed.** GitHub has a6f726f.
- **mcp**, in the main checkout `C:\dev\alankar`: f09d6bc, with 5 commits not pushed (5aa122d, e09d6ff, 9e0c6b3,
  bf3a56d, f09d6bc). **Both full suites passed on f09d6bc:**

  | Suite | Output file | Written | Result |
  |---|---|---|---|
  | Windows | bench/scripts/out/full-windows.txt | 2026-12-09 23:40:51 | 2445 passed, 0 failed, 58 skipped, 2 deselected |
  | Linux | bench/scripts/runs/linux/clone_suite.txt | 2026-12-09 23:50:58 | 2388 passed, 0 failed, 115 skipped, 2 deselected |

  **Don't merge mcp yet** (the owner, 2026-12-10). Merge only when 0.1.1 is ready to release, after the full
  suites pass and the owner has approved the Studio screenshots.
- **The owner's Claude Desktop config** has the `alankar` entry, pointing at `build/mcp-preview` (never delete that
  folder). Its backup is `claude_desktop_config.before-alankar-20261209-231958.json`, beside it. Switch the path to
  the installed `alankar.cmd` after 0.1.1.

**Alankar Studio, done and tested so far:**
- On this PC: it opens its window in 0.1 s; memory is a 21 MB working set, 2.9 MB of it private. It is 484 KB.
- `tests/test_studio.py`: 11 passed (2026-12-09 23:57:21, on f4d099e plus the fixes now committed in 362ebf3).
- **On the clean VM**, installer from f4d099e (`build/clean-machine/test-install.txt`, 23:54:11):
  - the installer exited 0 in 101 s, and the install is 634 MB;
  - the "Alankar Studio" Start-menu shortcut has the logo;
  - doctor, a build and a run all exited 0;
  - the demos: 4 ran, 1 skipped (AI), 0 failed.
- **The VM screenshots** are in `build/clean-machine/shots/studio/`:
  - 1-start-menu.png: the Start menu;
  - try-4.png: Examples, the speed demo opened;
  - try-5-40.png: the demo run, 148933 found in 1.6 s;
  - try-6.png: a mistake, "Line 21:" in red, with the line marked.
- **Found there and fixed in 362ebf3:**
  - a "Save the changes?" question when Studio opened with no program (a test now catches it);
  - the window ran under the taskbar on a 1280 × 800 screen.

**Done on 2026-12-10, the clean-VM test of the fixed Studio:**
- **The installer**, rebuilt at 94d8c56 (0 changed files; `build/release-studio/build.txt`, 08:45:51 to
  09:01:47): both steps exited 0, Studio is 484 KB, and the installer's SHA-256 starts 0852afea.
- **The installer's own pages:** the "Put Alankar Studio on the desktop" box is there, unticked by default. It was
  ticked, and the desktop shortcut appeared.
- **`build/clean-machine/test-install.txt`** (09:12:12, 94d8c56; the 1 uncommitted file was this VM-test script,
  committed next):
  - the installer exited 0 in 82 s, and the install is 641 MB;
  - the desktop shortcut is there;
  - `.alk` → `Alankar.Program`, which opens with `alankar-studio.exe "%1"`;
  - both Start-menu shortcuts have the logo;
  - doctor, a build and a run all exited 0;
  - the demos: 4 ran, 1 skipped (AI), 0 failed.
- **Opening a program from File Explorer:** greeting.alk shows the logo and the type "Alankar program". Enter
  (the same open command as a double-click) opened it in Studio, with no question and the window above the
  taskbar. F5 showed "Hello, Asha!" and Counting 1 to 3, finished in 1.8 s.
- **Examples:** the speed demo printed 148933, finished in 14.5 s. That was the first build on a fresh system,
  which is likely slower; yesterday's run was 1.6 s; not measured further. A mistake showed "Line 20:" in red,
  with the line marked.
- **`build/clean-machine/test-uninstall.txt`** (09:14:51): the uninstaller exited 0. The folder, the PATH entry,
  the uninstall entry, the Start-menu entries, the desktop shortcut and the `.alk` type are all gone. The user's
  `.alankar` (1.8 MB) is kept, as before. The VM was then shut down cleanly.
- **The screenshots** are in `build/clean-machine/shots/studio/`, numbered 1 to 9:
  - 1-desktop-box-unticked
  - 2-desktop-box-ticked
  - 3-installed-desktop-shortcut
  - 4-alk-file-in-explorer
  - 5-alk-opened-in-studio
  - 6-run-output
  - 7-demo-run
  - 8-mistake
  - 9-after-uninstall

  The owner approves them before 0.1.1 is merged.

**Not finished: the next steps, in order**
1. Done above.
2. Done above.
3. Done above (the CHANGELOG entry was written with the feature).
4. **Run both full suites on self-contained**, then push it. Don't release anything. Don't merge into master.
5. **Ask AI in Studio** ([plan-studio.md](plan-studio.md#ask-ai-planned-for-011-the-owners-request-of-2026-12-10-not-built-yet)):
   planned only. The owner said not to build it on 2026-12-10.
6. **Studio for Linux** (the GTK 4 plan in plan-studio.md), then LibTorch's CPU build for 0.1.1.
7. Keep the worktree `build/studio-wt` until 0.1.1 is released (the owner, 2026-12-10). Keep `build/mcp-preview`.

**Rules broken this session, and owned up to:** two code edits went through bash heredocs (alankar.iss; the result
was checked character by character and was correct). One command gave Python both a heredoc and `< /dev/null`;
it was stopped. From now on: the Edit and Write tools only, and nothing that reads stdin.

## Tomorrow's steps (the owner's, 2026-12-08), in order

1. **Merge `docs/plans/master-roadmap-2026-12-08.md` into `docs/plan-roadmap-2027.md` and the queue below,
   keeping existing details.** Already done on 2026-12-08 in commit d697277: check that it is all there (the
   file is committed unchanged).
2. **Rerun both full suites on the latest commit, with proof:** Windows first, then the Linux clone, never at
   the same time (`bench/scripts/runs/two_suites.sh`). Report the output file's timestamp, the commit in the
   run's first lines, and the pass, fail and skip counts. The run at 8b194eb was stopped part-way for the shutdown,
   so it counts for nothing. The last complete run was at adca7c9: 1 failure on each system, fixed in 8b194eb.
3. **Rebuild the releases, and run the demos runner:**
   - Windows: `python -m alankar.tools.release windows OUT`, then `installer OUT DIST`, which now also makes the
     `.tar.xz` for upgrades.
   - Linux, in WSL: `bench/scripts/runs/linux/build_release.sh`. It needs `ALANKAR_WINDOWS_HOME` set (see the
     script).
   - Then run `alankar demos` with the release's own launcher, and check the new versions layout and launchers
     in the built release.
4. **Finish `docs/release/CHANGELOG-draft.md` (now `CHANGELOG.md`) and `docs/release/release-page-0.1-draft.md`** with the measured
   sizes, SHA-256s and test counts (every "TO MEASURE" and "TO FILL"), and check `docs/release/known-limits.md`.
   **Show the release page draft to the owner, and publish nothing until the owner says OK.**
5. **Stop before the VirtualBox administrator prompt** (the clean-machine test), and ask.

**Done on 2026-12-09:**
1. **The merge:** checked. Everything in the master roadmap is in the roadmap (four items in other words).
2. **The suites:**
   - At 1c6ac16, Windows passed (2412/0/58). Linux failed 1 (2354/1/115): `test_the_graphics_card` expected
     the card's clock above 0, and an idle card in WSL reads 0 MHz (`nvidia-smi` too). The test now accepts 0:
     86fb935.
   - Both then passed at 86fb935 (Windows 2412/0/58, Linux 2355/0/115).
   - Rebuilding found the Linux builder broken since adca7c9: `linux()` hid `archive()` behind its tar file's
     name. Fixed, with a test, in 1c66771.
   - Both passed at 1c66771: Windows `bench/scripts/out/full-windows.txt`, 14:41:33, 2413 passed, 0 failed, 58
     skipped, 0 changed tracked files at the start and end; Linux `bench/scripts/runs/linux/clone_suite.txt`,
     14:51:08, 2356 passed, 0 failed, 115 skipped.
3. **The releases, built from 1c66771:**
   - Windows: `win_release_build.sh`, into `build/release-0.1`.
   - Linux: `linux/build_release.sh`, with `WSLENV=ALANKAR_WINDOWS_HOME/p`.
   - Each package, unpacked into a fresh folder (`win_check_package.sh`, `linux/check_package.sh`): 0.1.0,
     `doctor --core` and a program built and run all passed.
   - The demos, with the release's launcher (`win_release_demos.sh`, `build/release-0.1/demos.txt`): 5 ran, 0
     failed.
   - The VS Code extension 0.4.1 is packaged.
4. **The drafts** are filled in: sizes, SHA-256s, the tests, and memory (`peak_memory.ps1 -Release`, and
   `-KeepHome` for a later build). Linux's minimum glibc was found with `linux/glibc_needed.sh`: 2.28, and 2.32
   for the AI pillar. The release page was shown to the owner.
5. **Stopped before the VirtualBox administrator prompt.** The owner then approved it, and the clean-machine test
   ran (scripts in `bench/scripts/runs/clean`, results in `build/clean-machine/test-*.txt`):
   - VirtualBox 7.2.22 (core only, no network drivers), with Windows 11 Home from Microsoft's ordinary ISO, checked
     against its published SHA-256. The VM `alankar-clean-win11` is kept in `build/clean-machine/vm`, with the
     snapshot `clean-windows` (taken switched off: live snapshots crawl under Hyper-V). The ISO was deleted.
   - The first run found `alankar doctor` answering 1 on a fresh install, listing the on-demand pillars as MISSING.
     Fixed in d630eca: they show as "not yet", and real problems still fail.
   - Both suites passed at d630eca (Windows 2416/0/58, 19:28:11; Linux 2359/0/115, 19:37:36). The releases were
     rebuilt from it, and the demos ran 5/0 with the release's launcher (19:39:25).
   - The re-test from the snapshot passed: installed in 83 s, on the PATH, doctor 0, a program built and run, the
     demos 4 ran and 1 skipped (AI), and uninstalled. Only `.alankar` (1.8 MB of cache) is left, now in known-limits.
   - Not done: LibTorch's line in doctor says CUDA on a computer without NVIDIA (unchanged; in known-limits, for
     0.1.1).
6. **Alankar 0.1.0 is published (2026-12-09, 20:28 local; 2026-12-10 01:28:55 UTC):**
   https://github.com/hackingnuts-dev/alankar/releases/tag/v0.1.0
   - The 3% check against master (`release_vs_master.sh`, mains power, fastest of 10): the six core tasks were
     within -0.4% and +1.5%, with the same output. Then self-contained was merged into master (7f0602c).
   - The tag v0.1.0 is on the docs commit 89316ea. The files were built from d630eca; only the README and
     docs/release differ.
   - The owner signed the four files and SHA256SUMS with minisign 2.0.1 (key 3158CAE1E2DD2F8B). Alankar's own
     check (`verify_release_signatures.py`) verified all 5 and refused a changed copy. The secret-key scan was clean.
   - Downloaded back from GitHub: 10 files, `sha256sum -c SHA256SUMS` OK, and all 5 signatures verified.
   - Pushed: master, self-contained, and mcp (unmerged: it starts from 1c6ac16, and merges after its suites).
   - Next, per the priority change: step 5's local part (the mcp branch), then 0.1.1 (LibTorch's processor build
     on Windows without NVIDIA). `alankar upgrade`'s signed list of versions (the `versions` release) isn't
     published yet. Until it is, `alankar upgrade` in 0.1.0 says "The list of versions couldn't be read ...: HTTP
     Error 404" (checked with the release's launcher). Publishing a list naming 0.1.0 needs the owner's signature.

The run scripts are kept in `bench/scripts/runs` (and `runs/linux`). They used to live in the session scratchpad;
their outputs (`*.txt`) are ignored by git. Paths now point there, with no home folder in them. The demo kit is
committed in `examples/demos`.

## Step 5, local part (the `mcp` branch, 2026-12-09): built, waiting for 0.1

Built in a worktree (`C:\dev\alankar-mcp`, branch `mcp`, from 1c6ac16) while the full suites ran on the
checkout, so 0.1's commit is untouched. It merges after 0.1 is published.

- **`alankar mcp`** (`alankar/tools/mcp_server.py`, `mcp_app.py`): one MCP server over stdio, on the official MCP
  Python SDK (mcp 2.3.0).
  - Its tools: `rulebook`, `reference`, `list_programs`, `read_program`, `write_program` (saves and checks),
    `check`, `build`, `test`, `run` and `package`.
  - It works in one folder (`--root`).
  - `run` and `test` ask the person first, through MCP elicitation. That uses the SDK's `Resolve`/`Elicit`, so it
    works on protocol 2026-07-28 (input required) and on older ones. A program with mistakes isn't run, and the
    person isn't asked.
  - An assistant that can't ask runs nothing, unless the person started the server with `--allow-run` (sandboxed
    runs only). A run with the network always needs a yes.
  - `--settings` prints each assistant's settings.
- **The sandbox** (`alankar/tools/sandbox.py`, `sandbox_windows.py`, `sandbox_exec.py`):
  - Windows: an AppContainer (no network, no files but its own) inside a job object (memory, processes, and
    everything ended at the end).
  - Linux: Landlock, plus resource limits.
  - Both: the program's own folder (`.alankar/runs/NAME`) with a copy of the data files, a time limit, a clean
    environment, and output cut at 200,000 characters.
  - Found on the way: an AppContainer won't start without the real `USERPROFILE` and `LOCALAPPDATA`
    (CreateProcess says ERROR_ENVVAR_NOT_FOUND), so those two are kept.
- **`alankar rulebook`** (`alankar/ai/rulebook.py`): made from what `alankar write` teaches its AI, so it can't
  drift. It comes as the basics (22 KB: how to work, the rules, the maths words, the topics), each topic's rules,
  and a search over the sentences and maths. The whole rulebook is 180 KB.
- **`alankar new NAME`:** a first program (with a test), `ALANKAR-RULES.md`, `AGENTS.md`, `CLAUDE.md`
  (`@AGENTS.md`), `.mcp.json`, `.vscode/mcp.json`, `.codex/config.toml` and `.gitignore`. The server command is the
  installed launcher (`cmd /c alankar.cmd mcp` on Windows, which follows `alankar upgrade`), or this Python, from
  source.
- **Release:**
  - `mcp>=2.3,<3` added to the dependencies, and `requirements.lock` regenerated with uv's own command. Only
    additions; every pinned version is unchanged.
  - 27 packages added to `RUNTIME`, every one MIT, BSD-3-Clause, Apache-2.0, MIT-0 or PSF. They are listed in
    THIRD_PARTY_NOTICES.md.
  - Size: 44 MB more installed on Windows (pywin32 is most of it), and about 33 MB on Linux. Measure it again in
    the rebuilt releases.
- **Docs:** `docs/ai-assistants.md`, on connecting Claude Code, Claude Desktop, VS Code and Codex.
- **Tests** (`tests/test_ai_tools.py`, `tests/test_mcp.py`): 24, which pass on Windows and in WSL (Landlock 7).
  These were targeted runs, with the SDK on PYTHONPATH, not the full suites. The rest of the release and packaging
  tests also pass on the branch.
- **The real-app test:**
  - Claude Code 2.1.340, headless, with only the Alankar tools allowed, wrote a tip splitter. It checked clean the
    first time, and was packaged.
  - Its runs were declined, since nobody could answer the question in headless mode.
  - The same server then ran the app's 3 tests (all passed) and two runs, with a script answering yes: 1200, 10%
    and 4 people gave 330.00 each.
  - NOT RUN: Claude Desktop (not installed here), VS Code, Codex, and a window program in the sandbox.
- **Before merging:**
  - install the lock into `.venv` and the WSL venv;
  - run both full suites;
  - rebuild the releases and check `alankar mcp` from them, with nothing installed.

## Just done

Commit a84bbd4, "Reading JSON, the Apache-2.0 licence, and four messages that say what to write":
- JSON reading (`alankar/bridges/json_reading`): `the JSON in`, reading inside with `'s`, `item ... of`, `for
  each`, `the fields of`, `the length of`, `the kind of`, `is null`, and `as text`, `as a number`, `as a whole
  number`, `as yes or no`, `as a list of ...`, `as a table of ...`. Messages say where the mistake is. Windows,
  Linux and web pages.
- LICENSE (Apache-2.0) and NOTICE (Copyright 2026 ALANKAR SHARMA).
- Four message fixes: comparing with symbols, "an expense", a control called `item`, and `the number in`.
- The notes file `alankar language important.txt` is untracked and ignored. It held no secret, so history was not
  rewritten.

It is pushed only once both full suites pass on it. This handoff and the plan's move go in the commit after it.

## Benchmark status (Zig against Microsoft), 2026-12-07

On the `self-contained` branch. Fixed and pushed:
- e87959c: the C locale's character functions and strchr.
- ed752a9: all of Windows' maths functions, and sincos from Windows' sin and cos.
- 2e704f1: Alankar's own memcpy, memmove, memset, memcmp, strlen, memchr and strpbrk (`windows_runtime.c`).

Timed in turn after these fixes, every result is within 3% or faster, apart from what is still to check below:
- science +0.5%; sort −2.5%, matrices +2.4%, primes 0.0%, planets −0.1%, text −1.4%, files +0.8%.
- games +0.1% per frame (+1.2% on the slowest 1%); media −2.9% (−4.3%); ai +0.4%, with the same picture and
  accuracy.
- The website: `/list` −2.4%, `/bookings` −0.7%, `/all` −7.0%, `/` +1.0%.
- The 13-pillar run (30 rounds in turn) was stopped for the shutdown before speech. Up to then:
  - every result gave the same answers;
  - system, robotics, music, documents, maps, healthcare, automation, scheduling, security, cloud and vision were
    within 3% or faster;
  - two results were over 3%: robotics "camera" (+3.0%) and signals "events" (+7.7%).

**2026-12-08:** the scripts are in [bench/scripts](../bench/scripts/README.md). Timed again in turn:
- **Speech** (never timed before): within 3% everywhere, with identical answers. "speak (card)" is +2.0%, to
  re-check with 30 runs.
- **Robotics "DIFFERENT":** settled. Zig, Zig with the bridge compiled by cl, and Microsoft all print identical
  text. Robotics "camera" is +3.5% at 10 runs, to re-check with 30 runs.
- **Signals "events":** made about a third faster in both builds, with the same answers:
  - selection instead of an insertion sort;
  - each Hann window and its bit-reversal swaps kept once per size;
  - a spectrum's samples and zeros in two loops.

  Zig's build is still 7–10% slower than Microsoft's (best of 30: 11.5 against 10.5 ms). With the signals bridge
  compiled by cl it is level, so the cause is clang's code for this bridge.
  - Tried for the bridge alone, with no fix: no unrolling (for each loop, and for all), no vectorising, loop and
    function alignment, -O1, -O3, and JCC alignment.
  - "Tuning": Zig's `cc` takes `-mtune=X` as `-mcpu=X`, so those runs used AVX2 and FMA, which older processors
    lack. They don't count. Real tuning (`target("tune=...")` on the functions: only `tune-cpu` changes) gave
    nothing.
  - Frame pointers off (`-fomit-frame-pointer`): no change.
  - Not tried: a real profiler. Zig writes its debug information as a PDB, which no tool here reads. The owner said
    no profiler install for now.
  - **The owner's decision (2026-12-08):** the signals bridge is built by Microsoft's compiler, prebuilt at release,
    and joined in by Zig's linker. See `build.microsofts_object`, and the list in plan-self-contained.md of the
    parts that stay with Microsoft's compiler. With it, events is +0.4% and every signals kind is within 3%, with
    identical answers. Two things had to be kept apart:
    - the headers' printf options, shared by name with MinGW-w64's: without that, naming sounds couldn't find its
      model;
    - its request for `uuid.lib`.

Still to check:
- **Robotics "camera":** about +3.0–3.5% slower. It is clang's code for the robotics bridge: built by cl, it is
  level. These flags made no difference: -O3, -fno-unroll-loops, -falign-loops=32, -fno-slp-vectorize,
  -fno-vectorize and -fomit-frame-pointer.
- **Robotics "DIFFERENT":** an earlier run printed different results. The 12th-digit difference found was fixed by
  ed752a9, and robotics' own number check matches. This still needs confirming at the bit level.
- **Signals "events":** +7.7% in the stopped run. It needs re-timing.
- **Still to run:** the final 13-pillar run plus design (design is timed as a whole program by `two_ways.py`,
  because it has no `time_kinds`). Then both full suites, Windows then Linux.

## Next steps (2026-12-08), in order

**A. Benchmarks,** using [plans/zig-vs-msvc-investigation.md](plans/zig-vs-msvc-investigation.md):
1. Robotics first:
   - find the first value that differs;
   - compare the raw bits with the printed text;
   - check the FMA and fast-math flags in the C bridges and in the LLVM IR;
   - check the maths functions.

   The results must be correct. Tests are not loosened.
2. Then the cheap checks:
   - confirm that the Alankar objects are identical in both builds;
   - compare the zig cc flags and the C runtime functions each build imports.
3. Profile and fix only the slowdowns that are still over 3%.

No large tool installs (VTune, the Windows ADK) without asking. Anything not tested is marked **NOT RUN**.

**B. Add the owner's decisions to [plan-roadmap-2027.md](plan-roadmap-2027.md)** (done; the step numbers here
are those of the 2026-12-07 order: its step 6 is now step 7):
1. **Step 6:** custom GPTs retire on 11 December 2026.
   - So step 6 is first a skills-only ChatGPT/Codex plugin, which costs $0.
   - A remote MCP plugin comes later, and only after asking the owner. It needs HTTPS hosting, sandboxing,
     verification and review.
2. **MCP:** one MCP server, with the stdio and Streamable HTTP transports, built on the official MCP Python SDK.
3. **ESP32:**
   - The C3 first, through standard LLVM; then the C6 and H2.
   - The classic ESP32 and the S3 through Espressif's LLVM, by way of textual IR.
   - ESP-IDF layers in the style of esp-rs, and espflash.
   - Check which LLVM version llvmlite has.
   - Wokwi with the user's own token.
4. **WebAssembly:**
   - A direct WebAssembly backend, with the Python front end running in Pyodide, for the browser and the phone.
   - LLVM stays for native builds.
   - The front end is kept separate from the backends.
5. **Offline AI on the phone:**
   - Apple Foundation Models and Gemini Nano, with llama.cpp as the fallback.
   - Apache-2.0 models only (not Qwen2.5-Coder-3B).
6. **Signing:** SignPath after the first public release. Never create a Microsoft Artifact Signing account without
   asking.
7. **Notices:**
   - THIRD_PARTY_NOTICES.md;
   - FreeType under the FTL, and espflash under Apache-2.0;
   - no NVIDIA SDK files in the repository;
   - an SBOM at each release.

**C. Continue the self-contained plan.** Stop and ask before VirtualBox's administrator prompt.

**Step C status (2026-12-08, at 115e04f):**
- `python -m alankar.tools.release windows|linux|installer|test-tools` builds the self-contained Alankar:
  - Windows:
    - Python 3.14.11 embeddable, and the installer made by Inno Setup 7.1.1 (installed per user, no
      administrator);
    - **100.7 MB** to download, **539 MB** installed;
    - the signals bridge ships prebuilt by Microsoft's compiler.
  - Linux:
    - python-build-standalone 3.14.10, with `_dbm` (Berkeley DB, AGPL) left out;
    - a **120.8 MB** `.tar.xz`, **703 MB** unpacked.
- Zig isn't trimmed, because the download is under 200 MB.
- Full suite with the release's own Python on Windows: 2312 passed, 0 failed, 56 skipped.
- Clean Ubuntu 24.04.5 (a fresh WSL distribution, `alankar-clean`, with the system's Python hidden): it builds
  and runs, and installs internet, records and security. The suite: 2046 passed, 43 failed, 275 skipped,
  4 errors.
  - 46 were the Linux pillars that linked the system's own libraries through pkg-config (automation,
    documents, maps' windows, music, speech, scheduling, windows with GTK), so they needed -dev packages. The
    owner asked that users never need pkg-config or -dev packages. Now:
    - every such bridge, and raylib, is prebuilt in the release, for glibc 2.28;
    - programs load Linux's libraries when they first call one (trampolines, `bridges/linux/lazy.py`);
    - a missing library is named, with its Ubuntu package and the command, and the program asks at a terminal,
      never installing anything silently;
    - the bridge to LibTorch and its tools are prebuilt too, for glibc 2.32, as libstdc++'s headers ask;
    - see docs/linux-status.md.
  - Retested at d9e4067 on two fresh Ubuntu 24.04.5 WSL distributions:
    - `alankar-min` is the image as it comes;
    - `alankar-desk` adds a desktop's runtime libraries: 25.5 MB from apt, plus eSpeak NG at 5.2 MB.
    - Neither has `pkg-config`, and neither has a -dev package except `systemd-dev`. Ubuntu's own `systemd` and
      `udev` depend on it; it holds no headers or libraries (D-Bus interface XML and two .pc files); apt can't
      remove it without breaking systemd; and nothing in Alankar uses it.
    - The full suite ran as a normal user with systemd --user:
      - minimal: 2088 passed, 0 failed, 285 skipped;
      - desktop: 2094 passed, 0 failed, 279 skipped.
    - On the minimal one, a window or voice program builds, then names the missing library, its package and
      the command; at a terminal it asks, and "n" installs nothing.
  - 1 was the systemd timer, run as root. Run as a normal user (`tester`, with systemd --user), it passes.
- Minimum computer, measured:
  - The first build peaks at 1.3 GB of memory, while Zig makes its C runtime once. Later builds stay under
    200 MB.
  - Disk: about 700 MB.
- **Stopped for the owner:**
  - VirtualBox 7.2.22: its installer needs an administrator.
  - The Windows 11 evaluation page asks to "Register, then download", which is a sign-up.
- **Frozen-commit proof, 7e079c1 (2026-12-08), no edits during the runs:**
  - Windows full suite: 2325 passed, 0 failed, 59 skipped (`bench/scripts/out/full-windows.txt`, 15:41:36; 0
    changed tracked files at its start and end).
  - Linux full suite, a native clone on the dev Ubuntu: 2276 passed, 0 failed, 108 skipped.
  - Clean `alankar-min`: 2098 passed, 0 failed, 286 skipped. Clean `alankar-desk`, with the AI pillar
    installed: 2171 passed, 0 failed, 213 skipped.
  - The round before, at 41a29dc, found 3 failures, fixed in 7e079c1. From Windows, a program for Linux that
    needs glibc had lost its "build it on Linux" message, and `build_tools.toml` was missing from OWN_FILES.
- **A release's doctor** checks only what the release needs. Its own parts are fixed by the release itself;
  other people's tools (arduino-cli, wokwi-cli, QEMU, VS Code) are listed only when they are there. On both clean
  setups, no fix names pip, uv, winget, curl, npm, CMake, Ninja, Node.js or VS Code.
- **CMake and Ninja for Linux** are Alankar's own pinned download (`toolchain/build_tools.toml`, 31.4 MB,
  BSD-3-Clause and Apache-2.0), fetched by `install design` and `install speech` when needed.
- **AI on the clean desktop, as a user:** `alankar install ai` downloaded LibTorch for CUDA and NVIDIA's
  libraries (2.48 GB, every SHA-256 matched) and checked the RTX 5090. The digits example scored 97.56%, and the
  AI tests passed: 225 passed, 0 failed, 2 skipped. Asking a network about a picture needs `install games` on
  Linux (stb_image from raylib's source), as doctor says.
- **The Windows bridge to LibTorch** and its tools ship prebuilt (Microsoft's compiler, `/pathmap` so no folder of
  the builder's is in them). With Visual Studio hidden, the release's AI tests: 22 passed, 0 failed, 4 skipped.
- **No Build Tools on a Windows user's computer (owner's choice, 2026-12-08: ship them inside the release):**
  the Windows release now carries OpenCASCADE 8.0.2 and the design bridge (42 MB), whisper.cpp 1.9.6 with Vulkan
  (56 MB) and Microsoft's C++ runtime 14.44.35112 (1.8 MB, unchanged), all in `bridges/prebuilt`, built from the
  pinned sources by `release.py` with ALANKAR_HOME in the build folder (no home path in them). The release went
  from 555 MB to 663 MB on disk (Capstone adds 8.8 MB). `install design` and `install speech` say so and build
  nothing; a release's doctor no longer checks for the Build Tools. Licences: `THIRD_PARTY_NOTICES.md` (with
  Microsoft's redistribution terms, quoted from its Learn page; the Build Tools' own licence page gives no text to
  an automated fetch, so the owner should confirm their Visual Studio licence covers the Distributable Code).
  With Visual Studio hidden and a new Alankar home: install design, games and speech, make and build the bracket
  (its .exe runs with only Windows' folders on PATH), outline it (`build/win-fresh-user.txt`).
- **Machine-code reading** (`alankar outline`, `functions`, `instructions`) uses Capstone 5.0.9 (BSD-3, a
  pinned wheel in requirements.lock; 1.27 MB for Windows, 1.49 MB for Linux), not dumpbin or objdump. On six
  programs (three examples, cmd.exe, notepad.exe, python.exe) its functions, calls, imports, texts, outline and
  listing are the same as dumpbin's; only one invalid byte in data, in two of cmd.exe's 774 functions, is skipped.
  The whole analysis is 1.6% faster on cmd.exe and 24 to 39% faster on the others. A Linux program's instructions
  are now read on Windows too.
- **Pillars on demand:** each "pillar missing" error names its pillar; `build`, `run`, `test` and `debug` in a
  terminal offer that pillar's `alankar install` (which says size and licence and asks), then carry on. With
  `--no-input`, `ALANKAR_NO_INPUT` or no terminal they stop with the command. Checked in a real terminal in WSL
  (`script`): answering no downloads nothing; answering yes built raylib in a new home and the game was built.
- **Offline bundle:** `alankar bundle FOLDER [pillars]` puts each pillar's pinned files (once each, from the cache
  or downloaded, checked) in `FOLDER/files` with `bundle.toml` (name, size, SHA-256, URL, what, pillars);
  `alankar install --from FOLDER [pillar]` checks each file again, places it in the cache and runs the installs
  with `ALANKAR_OFFLINE` set, so `_fetch` refuses to download. On Linux the bundle also carries CMake and Ninja,
  and both LibTorch builds. Checked on Windows: games and documents bundled, then installed from the bundle into
  an empty home (raylib built, PDFium unpacked). A full Windows bundle is 46 files, 5.87 GB. Packs (minisign) and
  `alankar upgrade` are next.
- **Signature check (libsodium):** `alankar/bridges/signatures` checks minisign Ed25519 signatures, prehashed (ED)
  and legacy (Ed), with libsodium's `crypto_sign_ed25519_verify_detached` and BLAKE2b-512. libsodium is built by
  Zig from its pinned source into `alankar_signatures.dll` (352 KB) or `libalankar_signatures.so` (glibc 2.28,
  needs only libc.so.6). Each release carries it. Tests use real minisign 2.0.1 signatures (test keys deleted).
  minisign's own downloads were checked against its author's key. minisign 2.0.1 is pinned in
  `toolchain/signing.toml`, and unpacked in `~/.alankar/minisign/2.0.1` for making the owner's key.
- **No secret keys:** `alankar/tools/secrets_check.py` (also `python -m alankar.tools.secrets_check`). The release
  builder runs it on the repository and on the release. Checked against real minisign secret keys of both kinds.
- **Concept catalogue:** `docs/concept-catalogue.toml`, then `docs/concept-catalogue.md`: 265 concepts in 33
  areas (29 added from the master roadmap, and its ten case studies), none complete yet, 10 started (the board
  sentences; Wokwi and QEMU as tools).
- **The owner's signing key:** Ed25519, key number 3158CAE1E2DD2F8B. Only the public key is in the repository
  (`alankar/toolchain/alankar-signing.pub`); the secret key is on the owner's USB drive, never in the repository.
  The owner's test signature passed Alankar's own check, and a changed copy was refused.
- **Frozen round at 5948ed6:** Windows 2333 passed, 0 failed, 58 skipped; clean `alankar-min` 2099 / 0 / 292;
  clean `alankar-desk` 2172 / 0 / 219. The Linux clone suite, run at the same time as the Windows suite, had 1
  failure (a form-automation test got stray keystrokes, " c"); run alone afterwards (at 9ccba40, docs only on top):
  2277 passed, 0 failed, 114 skipped. The frozen-round script now runs the two suites one after the other, as the
  standing rule says.
- **Packs and `alankar upgrade`** (docs/plan-self-contained.md, part 7, "Built"): `alankar pack
  add|list|check|remove|trust|make|zip`, signed with minisign and checked with Alankar's libsodium, found as
  packages after a program's own; `alankar upgrade [--preview] [--check] [--back]` reads the signed
  `versions.toml` from the release tagged `versions`, and switches `current` only after the new version's
  `alankar doctor --core` passes. An installed Alankar now keeps each version in `versions/X.Y.Z` (installer, Linux
  package, VS Code extension 0.4.1). Tests: `tests/test_packs.py`, `tests/test_upgrade.py`, with a pack and a list
  signed by a minisign test key (secret key deleted).
- **The demo kit:** `examples/demos` (five demos under 50 lines: a bill splitter window, handwritten digits on
  the graphics card, a guestbook website, primes in Alankar and C++ as a speed chart, a 3D-printable phone
  stand), `alankar demos` (`alankar/tools/demos.py`: builds and runs them in `~/.alankar/demos`, never
  downloads; a missing pillar is skipped with its command), `docs/what-is-alankar.md` (one page, measured claims
  only, with where each was measured), and GitHub issue forms (`.github/ISSUE_TEMPLATE`). From the source on
  Windows: 5 ran, 0 skipped, 0 failed. Tests: `tests/test_demos.py`.
- **Suites at adca7c9** (Windows `bench/scripts/out/full-windows.txt`, 22:09:18, 0 changed tracked files at start
  and end: 2404 passed, 1 failed, 58 skipped; Linux clone: 2347 passed, 1 failed, 115 skipped). The one failure,
  the same on both, was `test_doctor_release`: `sections_here()` returned a new list instead of the one it
  names; fixed in the next commit.
- NOT RUN: the installer on a computer (it changes the user's PATH), so on the clean Windows machine. Also a real
  `alankar upgrade` between two built releases (none is published; the tests use stand-in versions), the new
  launchers inside a built release, the release builders with the signature library in them, the
  extension's Linux test (a link to bin/alankar: WSL has no Node.js), and the extension inside VS Code itself with
  an installed Alankar (the clean machine).
- **VS Code extension 0.4.0:** finds Python in this order: the setting, a `.venv`, the installed Alankar
  (`alankar.cmd` or `alankar` on the PATH, or `%LOCALAPPDATA%\Programs\Alankar`), then `python`. A release's
  Python gets `-I` everywhere the extension starts it. Its tests are `editor/vscode/test` (Node's runner, VS
  Code's API stood in for), and `tests/test_vscode_extension.py` runs them where Node.js is. Against the real
  Windows release (`build/self-contained-windows`, only Windows' folders on the PATH): found its
  `python\python.exe`, ran it with `-I`, and the language server imported. Packaged with the local `vsce`:
  `alankar-0.4.0.vsix`, 443 KB, not committed. Node.js is for development only.

**Follow-up the owner asked for (2026-12-08):** when python-build-standalone publishes CPython 3.14.11, move
`[linux]` in `alankar/toolchain/python.toml` to it, with its new size and SHA-256 from GitHub, so Windows (3.14.11)
and Linux match. Re-run the licence checks written there (editline, no _gdbm, _dbm dropped).

## The queue, in order

The owner's complete build order (set 2026-12-08, replacing the one of 2026-12-07). The owner's approved master
roadmap is kept as written in [plans/master-roadmap-2026-12-08.md](plans/master-roadmap-2026-12-08.md). The
details of every step, and the release plan, are in [plan-roadmap-2027.md](plan-roadmap-2027.md). Each step starts
only when the one before it is finished, unless the owner says otherwise.

**Release early, then keep releasing:** Alankar 0.1 ships publicly right after step 1 and the demo kit (the
Windows installer and the Linux package on GitHub Releases with SHA-256 checksums, signed with the owner's minisign
key, a changelog, a "known limits"
page, install instructions in the README, GitHub issue forms). **Show the owner the release page's draft and wait
for their OK before publishing.** Then a release whenever a step is finished and every test passes (about every 2
to 4 weeks; semantic versions; stable and preview channels; `alankar upgrade` updates Alankar itself). From 0.1
on: existing programs keep working, a deprecation warning for at least one release before anything is replaced,
and `alankar migrate` rewrites old programs. (`alankar update hello.alk` stays: a program's packages.)

**Hard rules for every step:** no capability lost; no speed loss over 3%; no GPL linked into Alankar programs;
nothing paid or hosted without asking; every download pinned with SHA-256; safety limits for mains, medical,
vehicle and space uses; read-only for brain and body interfaces, never controlling implants; never bypassing
locks, copy protection or security; test results
always reported with proof. Any trade-off that can't be avoided goes to the owner first.

**The concept catalogue** (2026-12-08): every system design and embedded design concept, each with a building
block, sentences, a runnable example (and a template where it fits), a simulation showing it working and failing,
and a docs page with trade-offs. The embedded half is built with steps 2 and 3; the system design half with steps
9 and 10. [concept-catalogue.md](concept-catalogue.md) shows which are complete. Edit
[concept-catalogue.toml](concept-catalogue.toml), then run `python -m alankar.tools.catalogue`. The ten case
studies (the owner's): a URL shortener, chat, a news feed, video streaming, ride sharing, payments, a search
engine, notifications, a distributed cache, a key-value store.

**Research decisions already made:** signing with the owner's minisign key, checked by Alankar's bundled libsodium
(Ed25519, BLAKE2b); apply to SignPath after the first public release; never create a Microsoft Artifact Signing
account without asking (billing starts on creation). Licences: THIRD_PARTY_NOTICES.md; FreeType under the FTL;
espflash under Apache-2.0; NVIDIA SDK files never in the repository; Microsoft's C++ runtime redistribution terms
recorded; an SBOM at release time.

**The owner's priority change (2026-12-09):** right after the 0.1 release, the local part of step 5 comes first,
before ESP32 and hardware (steps 2 and 3). That is `alankar mcp` over stdio (Claude Code, Claude Desktop, Codex,
VS Code), `alankar new` and `alankar rulebook`, so assistants can write, check, build, run (sandboxed, asking the
person), test and package Alankar programs on the owner's PC. The remote version (Streamable HTTP, hosted
sandboxes) stays for later, and only after asking. **Built on the `mcp` branch (see "Step 5, local part" below);
it merges after 0.1 is published.**

1. **Self-contained Alankar (current), then a demo kit.** [plan-self-contained.md](plan-self-contained.md): one
   download, with no Python, no Git, no Microsoft C++ Build Tools and no admin rights. Done: pillars on demand, the
   offline bundle, the signature check (libsodium), and the VS Code extension finding the installed Alankar.
   The owner's signing key is made (public key only in the repository). Signed packs and `alankar upgrade` are
   written (see the status above). Still to do: both releases built again with them, then the
   clean-machine test (stop and ask before VirtualBox's administrator prompt). It merges to master after both full
   suites, the benchmarks and the clean-machine test pass. Then the demo kit: a friendly README, five demos under
   50 lines each in `examples/demos/` (a desktop app, a GPU AI program, a small website, a speed chart against
   C++, a 3D model or a robot/ESP32 simulation), a script that runs them all, and a one-page "what is Alankar".
   Honest claims only.
2. **ESP32 and microcontrollers.**
   - The ESP32-C3 first, through standard LLVM's RISC-V; then the C6 and H2. The classic ESP32 and the S3
     through Espressif's LLVM, handed textual LLVM IR.
   - ESP-IDF for Wi-Fi, Bluetooth, pins, sensors and deep sleep, through layers modelled on esp-rs.
   - `alankar run on esp32` to build, flash (espflash, Apache-2.0) and show the serial output. esptool is GPL and
     may only run as a separate tool.
   - Wokwi when there's no board, with the user's own token (free plan: 50 CI simulation minutes a month);
     over-the-air updates.
   - The toolchain is downloaded on first use. Arduino boards keep working. Check llvmlite's LLVM version against
     the ESP toolchain's.
3. **Every hardware family and component, six levels:** (1) compile and flash for STM32, RP2040, AVR/SAMD,
   Teensy, nRF52/53, MSP430, PIC, Raspberry Pi, BeagleBone, x86, ARM64 (Apple M-series, Snapdragon, MediaTek),
   RISC-V; (2) FPGAs and CPLDs (Xilinx/AMD, Intel/Altera, Lattice), through Alankar to Verilog with Yosys and
   nextpnr, or the vendors' free tools run separately with consent; (3) a tested parts library, one description
   file per part generating plain-English sentences, tested in Wokwi, Renode or QEMU and on real hardware where
   possible, open to contributions checked before acceptance; (4) circuit design for passive and discrete parts
   (values, ngspice, heat/power/safety margins, BOM, open schematic and PCB files); (5) appliances (washing
   machines, TVs, smart-home devices, drones) only through official routes, never bypassing locks; (6) research
   and lab hardware: SCPI, VISA and LXI, data recording, simulation on the science pillar, digital twins. The
   first wave covers the most common parts; more are added continuously.
4. **README and learning docs:** 10 lessons, the generated reference, the cookbook, every example tested; the
   install section after step 1.
5. **AI tools and the connector:** `alankar new`, `alankar rulebook`, and `alankar mcp` (one MCP server, official
   Python SDK; stdio for Claude Code, Claude Desktop, Codex and VS Code; Streamable HTTP for claude.ai and
   ChatGPT). Tools: read the reference, write, check, build, run in a sandbox, test, package for Windows, Linux,
   web, phones and boards. Local use with permission prompts; a remote version in isolated sandboxes only after
   asking the owner (hosting costs).
6. **WebAssembly engine and docs website,** with "try it": a direct WebAssembly back end (no LLVM), the Python
   front end in Pyodide, LLVM kept for native builds, the front end separate from all back ends.
7. **ChatGPT/Codex plugin and offline AI providers:** custom GPTs retire on 11 December 2026, so a skills-only
   plugin first ($0); a remote MCP plugin later, after asking the owner. Offline: Ollama, LM Studio, any
   OpenAI-compatible server.
8. **Every kind of database:** SQL, NoSQL, vector, time-series, in-memory, embedded, cloud, NewSQL, multi-model,
   columnar, object storage, spatial (the named databases are in the roadmap's step 8). One sentence family;
   native wire-protocol clients (no GPL); values always sent separately from queries; transactions, pooling,
   streaming; migrations that show their plan first; secrets in the keychain; `alankar db`; local test servers
   only with consent; storage-engine building blocks (pages, B-tree, LSM, WAL, indexes, query planner) and a
   cookbook project that builds a small database.
9. **Big-software foundations:** modules and packages; multithreading and a task scheduler; SIMD and memory
   control; a debugger and a profiler; hot reload; an undo/redo engine; project files with autosave and crash
   recovery; a plugin system; scripting and expressions.
10. **Large-scale and distributed apps:** million-line codebases, async networking, gRPC/HTTP, message queues
    (Kafka, NATS, RabbitMQ), OAuth/OpenID Connect, OpenTelemetry, containers and Kubernetes (costs shown first),
    load and chaos tests.
11. **Supercomputers and new computers:** MPI and GPU clusters; quantum circuits as OpenQASM 3 (free simulators
    by default, cloud quantum computers only with the owner's account and the cost shown first); annealing and
    photonic SDKs; Lava for neuromorphic chips; edge AI accelerators (Coral, Jetson, NPUs).
12. **AI builder:** networks in plain English; AI inside apps; self-training with tests that reject worse models;
    LLMs (tokenizers, training, LoRA/QLoRA, quantization, inference, multi-GPU); chat-assistant apps; evaluation,
    red-teaming and model cards; licence tracking for all data and weights.
13. **Pro media pillars:**
    - GPU compute and shaders: Vulkan, DirectX 12, and CUDA through SPIR-V and PTX;
    - 2D canvas and vector drawing, and a 3D scene;
    - OpenImageIO and OpenEXR, and OpenColorIO;
    - hardware video encoding and decoding (NVIDIA through its MIT headers and the installed driver);
    - HarfBuzz and FreeType text, including Hindi;
    - an animation engine (keyframes, easing, Bézier);
    - OpenCV tracking and stabilising, and AI for video;
    - an audio timeline and a frame cache;
    - OpenFX plugins.
14. **Big games on Windows and Linux:** a Vulkan/DirectX 12 renderer, ECS, permissive physics (for example Jolt, MIT),
    3D audio, gamepads, glTF, multiplayer, an editor in Alankar Studio, Steam-ready builds. Proof: a complete 3D
    multiplayer game.
15. **Alankar Studio:** the IDE, with an AI panel and online and offline agents.
16. **Alankar Mobile:** [plans/alankar-mobile.md](plans/alankar-mobile.md) (iPhone and Android, on-device
    WebAssembly, the phone as a screen for the PC, optional cloud build off by default with its cost shown first,
    offline AI with Apache-2.0 models only; check the App Store's and Play's rules for apps that run code).
17. **Templates** for every kind of software.
18. **An After Effects-class app,** with its own name and design.
19. **A self-improving AI assistant built in Alankar,** with an evaluation gate (worse on any safety test means
    rejected), automatic rollback, and locks it can never change itself: budgets for compute, money and time; no
    new permissions, resources, network access, or changes to its own tests and gate without the owner's approval;
    automatic releases only within the owner's limits; full logs, an off switch, rollback to any version.
20. **Operating systems:** the desktop, as in the existing OS plan ([bare-metal.md](bare-metal.md)): boot on a VM,
    memory and processes, files, drivers, windowing, Alankar apps; then mobile in stages (ARM64, QEMU ARM64,
    Raspberry Pi, an open phone such as a PinePhone, a full phone experience with touch UI, launcher,
    notifications, power saving, permissions and an app store), with a faster first route: an Alankar interface
    on the Linux kernel (like Ubuntu Touch). Open devices only, since ordinary phones lock their bootloaders.

## Standing rules (the owner's)

- **The repository is public.**
  - Never commit binaries, anything from `~/.alankar/cache`, NVIDIA's or LibTorch's files, or secrets.
  - Check the staged files for secrets and binaries before every push.
  - Never rewrite history without asking.
- **Before any download or install,** say its size and licence. Never use `sudo`: give the exact command for the
  owner to run. An administrator prompt: stop and ask. Node.js and the AWS CLI: not without asking.
- **Don't sign up for or buy anything;** give the exact cost first.
- **No GPL linking.** libstdc++ under the GCC Runtime Library Exception is accepted; FFmpeg is LGPL-only; nothing
  from QEMU is bundled.
- **Never write to real disks, partitions or boot settings.**
- **Committing and pushing:**
  - Write the commit message with the Write tool, commit with `git commit -F`, then check it.
  - Messages end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
  - Never commit `.claude/commands/`.
  - Push to master only after both full suites pass: Windows, then the Linux clone suite, never at the same time.
- **Running commands:**
  - Every test command has a timeout.
  - No command that reads stdin without a heredoc or a pipe, and never `< /dev/null` together with a heredoc.
  - No code edits through bash heredocs (backslashes get mangled): use Edit or Write.
  - A pytest run beside another uses its own `--basetemp`.
- **In WSL:** uv and the pinned lock files.

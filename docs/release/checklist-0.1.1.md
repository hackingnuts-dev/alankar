# Release checklist: Alankar 0.1.1

Built from the local branch `release-0.1.1`: self-contained (594106b) with mcp (f09d6bc) merged in (eaa3e5b), the
owner's choice of 2026-12-11. Each step is ticked with its proof: the output file's time, the commit hash in the
run's first lines, and the pass/fail/skip counts. **Nothing is merged into self-contained or master, pushed or
published without the owner's OK at that step.**

## What's in 0.1.1

| | What | Where it is described |
|---|---|---|
| 1 | **The Alankar logo (Akshara):** the installer's icon, Add/Remove Programs' icon and the wizard's pictures; © Alankar Sharma, all rights reserved (NOTICE) | CHANGELOG |
| 2 | **Alankar Studio (Windows):** write, Run (F5), output below, mistakes in red, Answer box, File and Examples, build and run times; opens .alk files; works offline | CHANGELOG, README |
| 3 | **Ask AI in Studio, with the short guide:** off until turned on; your own Claude or OpenRouter key (Windows Credential Manager only) or a local model (Ollama, LM Studio); the model and cost shown before sending; the checker asks for fixes (3 tries; 5 with the short guide for a local model); nothing runs until Run | CHANGELOG, README, docs/plan-studio.md |
| 4 | **The AI connector, `alankar mcp`:** an MCP server for Claude Code, Claude Desktop, Codex and VS Code, in one folder, runs only in a sandbox and after a yes; `alankar new`, `alankar rulebook`, `alankar mcp --settings` | CHANGELOG, README, docs/ai-assistants.md |
| 5 | **Friendly upgrade messages:** "You're on the latest version (0.1.1). Alankar Sharma is working on the next one! 🚀", and "Couldn't check for updates: no internet connection? ..." with the reason | CHANGELOG |
| 6 | **The Start-menu shortcuts:** "Alankar" (opens `alankar interactive`) and "Alankar Studio"; a desktop shortcut if ticked; "Launch Alankar Studio" on the last page | CHANGELOG, README |
| 7 | `alankar run` builds for speed and reuses what it built (`alankar clear-runs`) | CHANGELOG |
| 8 | `alankar doctor` says plainly that AI uses LibTorch's NVIDIA build for now, on a computer without an NVIDIA card | CHANGELOG, known-limits |

Not in 0.1.1: LibTorch's processor build on Windows. It is first on the 0.1.2 list (below).

## 1. Before building

- [x] The laptop is on mains power, and no model is loaded in LM Studio (checked on 2026-12-11 before the suites and before the 3% check).
- [x] Focused tests on the release branch (mcp, ai tools, release, secrets, studio, Ask AI, doctor) pass: 164, 255
      and 112 passed.
- [x] **Both full suites, one after the other, on the release branch's commit:** Windows
      (`bench/scripts/runs/two_suites.sh`: `bench/scripts/out/full-windows.txt`), then Linux (a fresh clone of the
      branch: `bench/scripts/runs/linux/clone_suite.txt`). 0 failed in each.
      - 398d41e: Windows 11:56:28, 2537 passed, 0 failed, 58 skipped; Linux 12:06:30, 2465 passed, 0 failed, 130
        skipped.
      - 234b26e (after the HTTPS fix the clean VM found): Windows 12:52:43, 2539 passed, 0 failed, 58 skipped;
        Linux 13:02:29, 2467 passed, 0 failed, 130 skipped. Copies: `full-windows-234b26e.txt`,
        `clone_suite-234b26e.txt`.

## 2. Build (from the committed release branch, nothing changed)

- [x] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.1 bash bench/scripts/runs/win_release_build.sh` (the
      release, the installer and the upgrade .tar.xz into `build/release-0.1.1/dist`). Its first line shows the
      commit and "changed tracked files: 0". The builder refuses to finish if any secret key is in the repository
      or the release. (234b26e, 13:53:46 to 14:11:16; "No secret keys in the repository or the release.")
- [x] Linux: `bench/scripts/runs/linux/build_release.sh` with `ALANKAR_RELEASE_DIR` set to a new folder (never
      over 0.1.0's), and `WSLENV=ALANKAR_WINDOWS_HOME/p`. (234b26e, 14:14:44 to 14:21:09; its "uncommitted
      changes" are line endings only, as for 0.1.0.)
- [x] Each package, unpacked into a fresh folder (`win_check_package.sh`, `linux/check_package.sh`): `alankar
      --version` says 0.1.1, `doctor --core` passes, a program is built and run.
- [x] The demos with the Windows release's launcher (`win_release_demos.sh`): 5 ran, 0 failed (14:14:44).
- [x] `alankar mcp` from each built release (`mcp_release_check.py LAUNCHER WORK`): every step PASS (Windows and
      Linux: 11 passed, 0 failed; `check-windows.txt`, `check-linux.txt` 14:21:19).
- [x] **The 3% check against master** (14:23:17: the slowest task +0.9%, all with the same output) (`ALANKAR_RELEASE_DIR=build/release-0.1.1 bash
      bench/scripts/runs/release_vs_master.sh`, fastest of 10, mains power): no core task more than 3% slower than
      master, with the same output.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

Run twice: on a test installer from 234b26e (with Studio's screenshots; `build/clean-machine/results-0.1.1-vm-build`),
then on the release's own installer, SHA-256 7dd01678… (`results-0.1.1-release-installer`, 14:32:13 and 14:33:18).
The first pass, on 398d41e, found `alankar upgrade --check` failing with CERTIFICATE_VERIFY_FAILED on a fresh
Windows: fixed in 234b26e (truststore).

- [x] The installer's SHA-256 matches; it installs with no administrator prompt (90 s); `alankar` is on the PATH.
- [x] `alankar --version` says 0.1.1; `alankar doctor` answers 0; its LibTorch line is the plain one (the VM has
      no NVIDIA card).
- [x] The Start menu has "Alankar" and "Alankar Studio"; .alk files open with `alankar-studio.exe "%1"` (the
      registry, as installed).
- [x] Studio runs a program ("Total: 5050"; built in 0.46 s, ran in 0.78 s); Ask AI is off and offers to turn it
      on; with Claude chosen and no key, it shows the model and cost and nothing is sent.
- [x] `alankar mcp` from the installed copy: `mcp_release_check.py`, run by the installed Alankar's own Python,
      against the installed `alankar.cmd`: 11 passed, 0 failed.
- [x] `alankar upgrade --check` gives the friendly message ("You're on the latest version (0.1.1). ...").
- [x] The demos: 4 ran, 1 skipped (AI), 0 failed.
- [x] Uninstall: no uninstall entry, Start-menu entries, shortcuts, .alk type or `HKCU\Software\Alankar` left;
      only `.alankar` (the cache, 1.9 MB) is kept, as documented.
- [x] **The owner approves the Studio screenshots** (`build/clean-machine/shots/release-0.1.1/`): approved
      2026-12-11.

## 4. Sign (the owner, with the key on their USB drive)

- [x] `SHA256SUMS` for the files to publish, made in `build/release-0.1.1/publish` (`sha256sum -c`: 4 OK).
- [x] The owner signs each file and `SHA256SUMS` with minisign 2.0.1 (key 3158CAE1E2DD2F8B): 2026-12-11 15:24:56.
- [x] `python bench/scripts/runs/verify_release_signatures.py build/release-0.1.1/publish`: every signature
      verified by Alankar's own check, and a changed copy refused (15:28:13: 5 files, 0 problems).
- [x] `python -m alankar.tools.release versions-add` adds 0.1.1 (stable, 2026-12-11) to a copy of the published
      `versions.toml`; the owner signs it (15:26:39; verified from `versions-signed`: 1 file, 0 problems, a
      changed copy refused).
- [x] The secret-key scan (`python -m alankar.tools.secrets_check`): the repository, `publish`, `versions-signed`
      and both release folders: "No secret keys" (15:28:20).

## 5. Publish (only after the owner's final OK on the release page draft)

- [x] The owner approves `docs/release/release-page-0.1.1-draft.md` (2026-12-11).
- [x] Both full suites on the final commit, with no model loaded, before merging: f7d9d86 (mains power): Windows
      2539 passed, 0 failed, 58 skipped (15:48:48); Linux 2467 passed, 0 failed, 130 skipped (15:58:48).
- [x] Merged (fast-forward) into self-contained and master, tagged v0.1.1 (f7d9d86), pushed (16:07).
- [x] GitHub's runs on f7d9d86 failed one test only (the sandbox test's page stopped waiting after 30 s; the tests
      before it took 68.7 s there). Fixed in e19c0d8 (that test only); both suites passed on it (Windows 2539
      passed, 0 failed, 58 skipped, 16:53:53; Linux 2467 passed, 0 failed, 130 skipped, 17:03:42; the laptop was on
      battery at the start, which the owner accepted); pushed to self-contained and master (17:38:57), the tag left
      at f7d9d86; GitHub's runs on e19c0d8 passed (Linux and Windows, both branches, 18:03).
- [x] The release published (18:05:37, Latest, 10 files); downloaded back: identical, `sha256sum -c` OK, 5
      signatures verified and a changed copy refused.
- [x] `versions.toml` and its signature replaced in the release tagged `versions` (18:12:14), the 0.1.0 ones backed
      up first; downloaded back: identical to the signed copies, the signature verified; a fresh 0.1.0 copy's
      `alankar upgrade --check` offers 0.1.1 (18:13:44).
- [ ] With the owner's OK: merge release-0.1.1 into self-contained, then into master; tag v0.1.1; push.
- [ ] With the owner's OK: publish the GitHub release v0.1.1 with the files, then replace `versions.toml` and its
      signature in the release tagged `versions`.
- [ ] Download everything back from GitHub: `sha256sum -c SHA256SUMS` OK, every signature verified, and
      `alankar upgrade` on a 0.1.0 install finds 0.1.1.

## 6. After the release

- [ ] Ask the owner before pointing Claude Desktop's `alankar` entry at the installed copy.
- [ ] `build/studio-wt` may be deleted (kept until 0.1.1 is released).
- [ ] docs/handoff.md updated.

## The 0.1.2 list (in order)

1. **LibTorch's processor build on Windows**, for a computer without an NVIDIA card: a much smaller download, and
   `alankar install ai` chooses it. Before downloading anything for it, the owner is told its size, licence and
   SHA-256, and asked.
2. **"Fix with AI" in Studio** (the owner, 2026-12-11). Today Ask AI sends only the request typed in its box: not
   the program in the editor, nor the checker's mistakes from the last Run, so a different AI (or the same one
   later) can't fix a program it didn't just write. The button sends whichever AI is selected:
   - the program in the editor, whoever wrote it (the person or any AI);
   - the checker's mistakes, each with its line;
   - optionally, what the person expected it to show (a box, empty by default);
   - when it comes from the debugger (item 3), the line it stopped at and the variables' values there.

   It keeps Ask AI's rules: off until turned on, the model and a rough cost shown before Send, the same checker loop
   (3 tries; 5 with the short guide for a model on this computer), the answer replacing the program with Ctrl+Z to
   undo, and nothing run until Run is pressed.
3. **A beginner-friendly debugger in Studio** (the owner, 2026-12-11). Today `alankar debug` (the command line) and
   VS Code (the debug adapter, `alankar/debugger`) can pause, step and show values, but Studio has no debugger.
   Studio gets:
   - breakpoints: click a line number (a red dot), and `pause here` lines stop too;
   - a Debug button, then Step (one line) and Continue buttons, and Stop; the line about to run highlighted;
   - a panel with every variable's value, updated at each pause;
   - plain-English explanations at each step, such as "Line 3 added number (4) to total: total went from 6 to
     10.", and "This line runs 100 times" for a loop;
   - answering the program's questions in the Answer box while debugging.

   It reuses the runtime's debug mode (`alankar/runtime/debug.py`, with ALANKAR_DEBUG=protocol, as the VS Code
   adapter does), so a program debugged in Studio behaves as it does when run. A mistake found while debugging
   offers "Fix with AI" (item 2).
4. **The short guide for Claude and OpenRouter too** (the owner, 2026-12-11), to cut the cost per request. Today
   only a model on this computer gets the short guide (about 6,000 to 8,000 tokens; `alankar/ai/compact.py`); Claude
   and OpenRouter get the full one (about 45,000 tokens in, so "up to $0.17 for one try" with Claude Sonnet).
   `ALANKAR_AI_GUIDE=short` already chooses it for any provider, so this is: measure it first, with the fixed
   requests of `bench/scripts/ask_ai_bench.py` (which today takes only lmstudio and ollama) run on Claude and an OpenRouter model, short against full guide
   (right answers, tries, mistakes, and the cost each), with the owner's OK and a budget before any paid call;
   then make the short guide the default for them if it is as right, keeping the full one as a setting. The cost
   Studio shows before Send follows the guide it will send.
5. Make `tests/test_automation.py::test_a_form_is_read_filled_in_and_sent` sturdy on Linux (docs/handoff.md, Fix
   later).
6. Ask AI's benchmark (`bench/scripts/ask_ai_bench.py`) on DeepSeek-R1-8B and QwQ-32B, when the owner says so.
7. Try the connector with VS Code and Codex, and a program with a window in the sandbox. (Claude Desktop: tried
   by the owner on 2026-12-11 with the installed 0.1.1; it wrote and ran a program and asked before the run.)
8. An Inno Setup AppMutex, so uninstalling while Studio is open can't leave files behind (a suggestion).

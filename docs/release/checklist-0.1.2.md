# Release checklist: Alankar 0.1.2

Built from the local branch `release-0.1.2` (from master at 0.1.1's e19c0d8). Each step is ticked with its proof:
the output file's time, the commit hash in the run's first lines, and the pass/fail/skip counts. **Nothing is
merged into self-contained or master, pushed or published without the owner's OK at that step.**

## What's in 0.1.2 (the owner's list, 2026-12-12)

| | What | Commits |
|---|---|---|
| 1 | **Missing sounds and pictures:** a game runs on without one; 7 built-in sounds and 9 pictures made by code; `alankar assets`; Studio's Run > Create placeholders | 6f26b7f, bf5861b, 47ffd41 |
| 2 | **Fix with AI** in Studio (Ctrl+Shift+K): fixes the program in the current tab until the checker passes and it runs 10 s; Alankar's own sure fixes first; just the broken lines for a longer program; never worse than before | 49fe1fc, a129b22, a3db719 |
| 3 | **The smarter AI:** a games section, with two worked and tested games, in the full and short guides | a3db719 |
| 4 | **The Answer box:** a question puts the cursor there, highlighted, and waits; the cursor goes back to the code after | c8bd7d3, 3a747e0 |
| 5 | **Tabs** in Studio: each with its own program, output and run; reopened next time | 8f5b2a2 |
| 6 | The owner's run-and-gun game as the main test (copies in `build/`, never the owner's file) | |

Not in 0.1.2 (in 0.1.3): the Studio debugger, LibTorch's processor build, the browser plan. Not yet placed:
"Package as a Windows game", and a run-and-gun task in the AI benchmark (ask the owner).

## 1. Before building

- [ ] The laptop is on mains power, and no model is loaded in LM Studio.
- [ ] **Both full suites, one after the other, on the release branch's commit:** Windows
      (`bench/scripts/runs/two_suites.sh`: `bench/scripts/out/full-windows.txt`), then Linux (a fresh clone of the
      branch: `bench/scripts/runs/linux/clone_suite.txt`). 0 failed in each.

## 2. Build (from the committed release branch, nothing changed)

- [ ] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.2 bash bench/scripts/runs/win_release_build.sh`.
- [ ] Linux: `bench/scripts/runs/linux/build_release.sh` into a new folder.
- [ ] Each package, unpacked into a fresh folder: `--version` says 0.1.2, `doctor --core` passes, a program runs.
- [ ] The demos with the Windows release's launcher.
- [ ] **The 3% check against master** (`release_vs_master.sh`, fastest of 10, mains power).

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

- [ ] The installer's SHA-256 matches; it installs with no administrator prompt; `alankar --version` says 0.1.2;
      `doctor` answers 0; the demos run.
- [ ] Studio: tabs (two programs, each with its own output; reopened after closing Studio).
- [ ] Studio: the Answer box (focused, highlighted, waits; "abc" asked again).
- [ ] Studio: Fix with AI with the stand-in AI (the test-run box said before Send; the fixed program in the
      editor, not saved).
- [ ] The built-in sounds and pictures (`alankar assets`, `alankar assets missing`), and the owner's game copy
      running with them.
- [ ] Uninstall leaves only `.alankar`.
- [ ] **The owner approves the screenshots.**

## 4. Sign, then 5. Publish

As for 0.1.1 (docs/release/checklist-0.1.1.md): the owner signs with the key on their USB drive; the release page
draft (`docs/release/release-page-0.1.2-draft.md`) approved; both suites on the final commit; merge, tag, push and
publish only with the owner's OK at each step.

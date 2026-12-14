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

- [ ] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.3 bash bench/scripts/runs/win_release_build.sh`. It prebuilds
      the bridge to LibTorch for both Windows builds (NVIDIA and processor), so both must be installed here.
- [ ] Linux: `bench/scripts/runs/linux/build_release.sh` into a new folder.
- [ ] Each package, unpacked into a fresh folder: `--version` says 0.1.3, `doctor --core` passes, a program runs.
- [ ] The demos with the Windows release's launcher.
- [ ] **The 3% check against master** (`release_vs_master.sh`, fastest of 10, mains power).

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
Both fixed in the driver. The tab ✕ was then made darker and 2 pixels thick at 100%. Everything below is from the
pass after that.

- [ ] The installer's SHA-256 matches; it installs with no administrator prompt; `alankar --version` says 0.1.3;
      `doctor` answers 0; the demos run.
- [ ] Studio: the tab ✕ (highlighted under the mouse).
- [ ] Studio: the debugger (a breakpoint, paused, the Debug panel's explanation and values, Stop).
- [ ] Studio: a picture in Fix with AI (shown before Send, counted in the cost), with the stand-in AI.
- [ ] Studio: the review of the AI's changes (the diff, Apply all; the file on disk unchanged until Run).
- [ ] `alankar install ai` chooses LibTorch built for the processor (the VM has no NVIDIA card); a network trains
      and answers; doctor says so.
- [ ] With 3D acceleration off: doctor names OpenGL 1.1, and the game's message says what to do, in Studio.
- [ ] Uninstall leaves only `.alankar`.
- [ ] **The owner approves the screenshots.**

## 4. Sign (the owner, with the key on their USB drive)

- [ ] The files to publish in `build/release-0.1.3/publish`, with `SHA256SUMS`.
- [ ] `python -m alankar.tools.release versions-add` adds 0.1.3 to a copy of the published `versions.toml`.
- [ ] The owner signs the files and `versions.toml` with minisign (key 3158CAE1E2DD2F8B).
- [ ] `python bench/scripts/runs/verify_release_signatures.py`, and the secret-key scan.

## 5. Publish

Each step with the owner's OK, asked separately.

- [ ] The owner approves `docs/release/release-page-0.1.3-draft.md`.
- [ ] Both full suites on the final commit before merging.
- [ ] self-contained and master fast-forwarded, tagged v0.1.3, pushed.
- [ ] The release published; downloaded back and checked.
- [ ] `versions.toml` and its signature replaced in the release tagged `versions`.

## 6. After the release

- [ ] docs/handoff.md updated.
- [ ] Ask the owner before pointing Claude Desktop's `alankar` entry at 0.1.3.

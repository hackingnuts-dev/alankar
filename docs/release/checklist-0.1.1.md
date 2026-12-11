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

- [ ] The laptop is on mains power, and no model is loaded in LM Studio.
- [ ] Focused tests on the release branch (mcp, ai tools, release, secrets, studio, Ask AI, doctor) pass.
- [ ] **Both full suites, one after the other, on the release branch's commit:** Windows
      (`bench/scripts/runs/two_suites.sh`: `bench/scripts/out/full-windows.txt`), then Linux (a fresh clone of the
      branch: `bench/scripts/runs/linux/clone_suite.txt`). 0 failed in each.

## 2. Build (from the committed release branch, nothing changed)

- [ ] Windows: `ALANKAR_RELEASE_DIR=build/release-0.1.1 bash bench/scripts/runs/win_release_build.sh` (the
      release, the installer and the upgrade .tar.xz into `build/release-0.1.1/dist`). Its first line shows the
      commit and "changed tracked files: 0". The builder refuses to finish if any secret key is in the repository
      or the release.
- [ ] Linux: `bench/scripts/runs/linux/build_release.sh` with `ALANKAR_RELEASE_DIR` set to a new folder (never
      over 0.1.0's), and `WSLENV=ALANKAR_WINDOWS_HOME/p`.
- [ ] Each package, unpacked into a fresh folder (`win_check_package.sh`, `linux/check_package.sh`): `alankar
      --version` says 0.1.1, `doctor --core` passes, a program is built and run.
- [ ] The demos with the Windows release's launcher (`win_release_demos.sh`): 5 ran, 0 failed.
- [ ] `alankar mcp` from each built release (`mcp_release_check.py LAUNCHER WORK`): every step PASS.
- [ ] **The 3% check against master** (`ALANKAR_RELEASE_DIR=build/release-0.1.1 bash
      bench/scripts/runs/release_vs_master.sh`, fastest of 10, mains power): no core task more than 3% slower than
      master, with the same output.

## 3. The clean-VM pass (VM `alankar-clean-win11`, from the snapshot `clean-windows`)

- [ ] The installer's SHA-256 matches; it installs with no administrator prompt; `alankar` is on the PATH.
- [ ] `alankar --version` says 0.1.1; `alankar doctor` answers 0; its LibTorch line is the plain one (the VM has
      no NVIDIA card).
- [ ] The Start menu has "Alankar" and "Alankar Studio"; double-clicking an .alk file opens Studio.
- [ ] Studio runs a program; Ask AI is off and offers to turn it on; nothing is sent without a key.
- [ ] `alankar mcp` from the installed copy: `mcp_release_check.py` against the installed `alankar.cmd`.
- [ ] `alankar upgrade --check` gives the friendly message.
- [ ] The demos: 4 ran, 1 skipped (AI), 0 failed.
- [ ] Uninstall: no uninstall entry, Start-menu entries, shortcuts, .alk type or `HKCU\Software\Alankar` left;
      only `.alankar` (the cache) is kept, as documented.
- [ ] **The owner approves the Studio screenshots** (`build/clean-machine/shots/`).

## 4. Sign (the owner, with the key on their USB drive)

- [ ] `SHA256SUMS` for the files to publish, made in `build/release-0.1.1/publish`.
- [ ] The owner signs each file and `SHA256SUMS` with minisign 2.0.1 (key 3158CAE1E2DD2F8B).
- [ ] `python bench/scripts/runs/verify_release_signatures.py build/release-0.1.1/publish`: every signature
      verified by Alankar's own check, and a changed copy refused.
- [ ] `python -m alankar.tools.release versions-add` adds 0.1.1 (stable) to a copy of the published
      `versions.toml`; the owner signs it.

## 5. Publish (only after the owner's final OK on the release page draft)

- [ ] The owner approves `docs/release/release-page-0.1.1-draft.md`.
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
2. Make `tests/test_automation.py::test_a_form_is_read_filled_in_and_sent` sturdy on Linux (docs/handoff.md, Fix
   later).
3. Ask AI's benchmark (`bench/scripts/ask_ai_bench.py`) on DeepSeek-R1-8B and QwQ-32B, when the owner says so.
4. Try the connector with Claude Desktop, VS Code and Codex, and a program with a window in the sandbox.
5. An Inno Setup AppMutex, so uninstalling while Studio is open can't leave files behind (a suggestion).

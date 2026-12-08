# Handoff: Linux steps 4 and 5

**Finished and merged into master on 2026-12-07.** Every item below that was half done is done:
- AI builds and runs on Linux (tests/test_ai.py: 19 passed).
- Sound and speech were reviewed and tested (49 passed).
- The status page lists no Windows-only pillar.
- Both full suites pass: Windows 2084 passed, 51 skipped; Linux 2029 passed, 106 skipped. None failed on either.
- Windows speed is unchanged (`alankar bench --runs 30` against master, every task within noise).

What follows is the handoff as it was written before the shutdown, kept as the record of step 4.

This is the state of branch `wip-linux-step4`, saved on 2026-12-06 before a shutdown. It has **not** been through the full Windows and
Linux test suites. Don't merge it into master until it has (see "Next steps").

`master` is at step 3 (82aee06, pushed). This branch adds:
- b544229, step 4 part 1: GTK 4 windows, and the glibc way of linking. This commit's `tests/test_linux.py` didn't parse;
  the work-in-progress commit fixes that.
- One work-in-progress commit with everything else below.

## The plan, as a reminder

1. Alankar's own C and C++ with Zig: done (master).
2. Websites, live connections and records: done (master).
3. The internet and the cloud: done (master).
4. **Pillars that use Linux's own libraries**: almost done (this branch).
5. **Reading Linux programs (`alankar outline` for ELF)**: done (this branch), but not yet run on Linux after the last merge.

## Done (each tested by itself on both systems, but not yet together)

Programs that use Linux's own libraries are linked dynamically with glibc (`x86_64-linux-gnu.<this glibc>`), with
`$ORIGIN` as their library path. Every other program stays one static musl file. See `alankar/bridges/linux/__init__.py`.

| Pillar | How on Linux | Tested on Linux | Tested on Windows |
|---|---|---|---|
| Windows (buttons, menus, lists) | GTK 4 (`bridges/linux/gtk_ui.c`), driven in tests through AT-SPI (`tests/atspi_driver.py`, `tests/window_driver_linux.py`) | test_windows: 21 passed, 3 of 3 runs | yes |
| Vision and identify | ONNX Runtime 1.32.0 for Linux, taken from the same pinned NuGet package | 24 passed | 70 passed |
| Games, media, robot view, health views | raylib 6.2 built by Zig for glibc (X11 or Wayland); FFmpeg 8.1.4 **LGPL-only** build (pinned as `[ffmpeg_linux]`, licence checked on every install) | 152 passed | 160 passed |
| Python, C functions, PostgreSQL | libpython loaded with dlopen; ELF `.o`/`.a` read and checked (`bridges/linux/c_objects.py`); PostgreSQL through a small glibc helper, `alankar-postgres`, placed beside the program | all passed (python 19, c 7, database 12) | all passed |
| Documents and map windows | fontconfig, FreeType and HarfBuzz; PDFium for Linux (pinned `[pdfium_linux]`); CUPS; cairo and GTK 4 | 43 passed | 43 passed |
| Design (shapes and 3D) | OpenCASCADE 8.0.2 built once with Zig, CMake and Ninja into `~/.alankar/cache/occt-8.0.2-linux-gnu` (LGPL 2.1 with Open CASCADE's exception, licence files beside every program) | 37 passed | 57 passed (with ai) |
| System readings | /proc and /sys, NVML, hwmon; priorities as nice values, put back by a guard | 28 passed | 30 passed |
| Scheduling | systemd user timers, D-Bus notifications, ICU | 41 passed | 36 passed |
| Automation | Alankar's own C for planned file changes (to the freedesktop Trash); AT-SPI and XTest for other programs | 11 passed (3 runs) | 10 passed |
| Step 5: `alankar outline`, `functions`, `instructions` for ELF | `understand/elf.py` reads ELF; objdump disassembles; a `.alankar` section names the runtime's functions (`bridges/linux/outline_names.h`) | 5 passed (before the later merges) | 10 passed |

Downloads made, each checked against its size and SHA-256 and pinned:
- FFmpeg LGPL for Linux, 48.8 MB, LGPL v3.
- PDFium for Linux, 3.96 MB, BSD-3 and Apache-2.0.
- LibTorch CPU 2.12.1, 128 MB, BSD-3, SHA-256 `78b99d29…c5d4`.
- cmake and ninja wheels, in `requirements-linux-build.lock`.

Everything else came from the Windows cache, checked first.

## Half done

- **AI (networks) on Linux**: the code is written but has never been built or run. It was blocked on GCC's C++ headers,
  and `libstdc++-15-dev` is now installed. LibTorch for Linux uses libstdc++, so its bridge (`bridges/torch/linux.py`)
  is compiled against libstdc++'s headers and is its own `libalankar_torch.so`. `ai` is still in
  `platforms.WINDOWS_ONLY`.
- **Sound and speech (microphone, playing, speech)**: this agent was **stopped part-way** ("now edit the individual
  tests"), and its work is unreviewed. Its entries are already removed from `platforms.py`. Its new files are
  `speech_sound_linux.c` and `speech_voice_linux.c` (PulseAudio, speech-dispatcher), with changes in the speech bridge
  and in `tests/test_speech.py` and `tests/test_signals.py`. Review it and finish it.
- **Step 5 on Linux after the merges**: the last Linux run of `tests/test_understand.py` failed for an unrelated reason
  (`compiler.py` was being edited at the time). Rerun it.
- **docs/linux-status.md**: step 5 is written up, but the step 4 table and paragraphs aren't. Each agent's paragraph is
  in its report, and in short in the table above.

## Failing tests, and why

- `tests/test_linux.py::test_the_status_page_lists_exactly_what_is_windows_only` fails, as it should: the table in
  `docs/linux-status.md` must be replaced with `platforms.markdown_table()`, which now lists only `ai`.
- **Not yet run on both systems together**: the full suites. Every agent tested its own files, and the shared files
  (`compiler.py`, `doctor.py`, `install.py`, `bridges/linux/__init__.py`) were edited by several agents at once.
  `doctor.py` was rewritten whole by one agent. I checked that every agent's doctor check is still there, but nothing
  more.
- A quick Windows run of test_speech, test_signals, test_linux and test_understand was started just before saving.
  Its result is under "Last check" at the end.

## Known differences and small things to fix

- **A folder's files come in disk order on Linux** (`FindFirstFileW` in `bridges/linux/windows_api.c` uses `readdir`).
  Vision's per-file lines and automation's plan numbers differ from Windows because of it. Sorting there would make them
  match.
- **Vision text order on a messy photo**: `by_reading_order` in `vision_models.c` isn't a strict order, so near-ties come
  out differently with MSVC's and glibc's `qsort`.
- **`alankar schedules` help text** in `tools/cli.py` still says "Windows Task Scheduler".
- **CUPS** (building the bridges from source only): Ubuntu's `cups.pc` needs gnutls and avahi's .pc files. The
  bridge falls back to `/usr/include/cups/cups.h`. A release has it prebuilt; programs load libcups when first used.
- **Windows bug, already there before this work**: a Python program run with `ALANKAR_PYTHON_HOME` pointing at a folder
  with no Python crashes (0xC0000005) with no message.
- **The FFmpeg ffmpeg-vs-ffmpeg test** is skipped on Linux, because there's no `ffmpeg` on PATH and Ubuntu's own GPL
  build must not be used.
- **OCCT on Linux** carries a private libc++ in each `.so`, so it's 66 MB against 42 MB on Windows.

## Next steps, in order

1. Check out `wip-linux-step4` (the working tree on Windows is already this branch).
2. **Sound and speech**: review the stopped agent's work (the diff in `bridges/speech`, `bridges/signals`, and
   `tests/test_speech.py` and `test_signals.py`), finish the tests, and run them on both systems.
3. **AI on Linux**: remove `ai` from `platforms.WINDOWS_ONLY`, run `alankar install ai` in WSL, then run
   `tests/test_ai.py` there. Check that `libalankar_torch.so` builds and links with LibTorch, which LibTorch `.so` files
   land beside a program (libtorch, libtorch_cpu, libc10, libgomp), that "showing progress" prints in order, and that
   the digit reader passes.
4. Replace the table in `docs/linux-status.md` with `platforms.markdown_table()`, and add each pillar's paragraph, the
   licences (FFmpeg LGPL v3, PDFium, LibTorch CPU BSD-3, OCCT LGPL 2.1 with the exception) and the glibc section.
   Mention `requirements-linux-build.lock` in `docs/linux.md` and the doctor.
5. Run the full suites, each with a timeout:
   - Windows: `.venv/Scripts/python -m pytest tests -q -p no:cacheprovider`, with the default basetemp. The last
     result on master was 2072 passed, 23 skipped. Speed must stay the same.
   - Linux: `clone_suite.sh` on a native clone. The last result on master was 1651 passed, 108 skipped.
6. Split this branch into the step 4 and step 5 commits, merge into master, and push.
7. Then the queued work:
   - the LibTorch **CUDA** option (state its full size with CUDA's libraries and its licences first; test on the
     RTX 5090 in WSL; pick the GPU automatically, falling back to the processor with a plain note);
   - Alankar for AI tools (`alankar new`, `alankar rulebook`, `alankar mcp`, and a plan for a remote version);
   - the documentation website.

## Last check
Windows, test_speech + test_signals + test_linux + test_understand (rerun on 2026-12-07): 538 passed, 9 skipped,
1 deselected, 1 failed. The failure is the expected docs-table one (`test_the_status_page_lists_exactly_what_is_windows_only`).

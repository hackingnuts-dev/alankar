# Handoff: where Alankar's work stands, and what comes next

Updated 2026-12-07 (the queue: the owner's new build sequence). Earlier handoffs: [Linux steps 4 and 5](handoff-linux.md) (finished and merged).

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

## The queue, in order

The owner's build sequence (set 2026-12-07). The details of every step are in
[plan-roadmap-2027.md](plan-roadmap-2027.md). Each step starts only when the one before it is finished, unless the
owner says otherwise.

**Hard rules for every step:** no capability lost, no speed loss over 3%, no GPL linked into programs, and nothing
paid without asking first. Any trade-off that can't be avoided goes to the owner first.

1. **Self-contained Alankar (current).** [plan-self-contained.md](plan-self-contained.md): one download, with no
   Python, no Git, no Microsoft C++ Build Tools and no admin rights. Zig builds are done, and the
   Zig-against-Microsoft benchmarks are being run again after the fixes in 927a1db. Still to do: the rest of the
   parts, then the clean-machine test (stop and ask before VirtualBox's administrator prompt). It merges to master
   after both full suites, the benchmarks and the clean-machine test pass.
2. **ESP32 and microcontrollers, full depth.**
   - The RISC-V ESP32-C3, C6 and H2 first, through standard LLVM. Then the classic ESP32 and the S3, through
     Espressif's LLVM.
   - ESP-IDF for Wi-Fi, Bluetooth, pins, sensors and deep sleep.
   - `alankar run on esp32` to build, flash and show the serial output. It uses espflash (MIT or Apache-2.0).
     esptool is GPL and may only run as a separate tool.
   - Wokwi when there's no board, and over-the-air updates.
   - The toolchain is downloaded on first use. Arduino boards keep working.
3. **README and learning docs:** the install section after step 1, and lessons and recipes for steps 2 and 4.
4. **AI tools:** `alankar new`, the rulebook and `alankar mcp`.
5. **A shared WebAssembly engine and the docs website,** with "try it".
6. **ChatGPT "Alankar Coder" and offline AI providers.**
7. **Big-software foundations:**
   - modules and packages;
   - multithreading and a task scheduler;
   - SIMD and memory control;
   - a debugger and a profiler;
   - hot reload;
   - an undo/redo engine;
   - project files with autosave and crash recovery;
   - a plugin system;
   - scripting and expressions.
8. **Pro media pillars:**
   - GPU compute and shaders: Vulkan, DirectX 12, and CUDA through SPIR-V and PTX;
   - 2D canvas and vector drawing, and a 3D scene;
   - OpenImageIO and OpenEXR, and OpenColorIO;
   - hardware video encoding and decoding;
   - HarfBuzz and FreeType text, including Hindi;
   - an animation engine (keyframes, easing, Bézier);
   - OpenCV tracking and stabilising, and AI for video;
   - an audio timeline and a frame cache;
   - OpenFX plugins.
9. **Alankar Studio.**
10. **Alankar Mobile:** [plans/alankar-mobile.md](plans/alankar-mobile.md).
11. **Templates.**
12. **The flagship proof project:** a motion graphics app on the level of After Effects, with its own design.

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

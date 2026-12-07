# Plan: the build sequence for 2027

**Status:** the owner's sequence, set on 2026-12-07. It replaces the old queue in [handoff.md](handoff.md). Step 1
is under way. Nothing in steps 2 to 12 is built yet, and none is started until the step before it is finished
(or the owner says otherwise). Every size, time and cost here is an estimate, to check again before the step
starts.

## The hard rules, for every step

- **No capability lost.** Every feature, pillar and board that works today still works, the same way.
- **No speed lost over 3%.** `alankar bench` and each pillar's speed test are run before and after; no task gets
  more than 3% slower. A loss that can't be won back is brought to the owner before anything ships.
- **No GPL linked into programs.** A GPL tool may only run as a separate program, never linked or bundled into
  what Alankar builds. libstdc++ under the GCC Runtime Library Exception is accepted; FFmpeg stays LGPL-only.
- **Nothing paid without asking.** No sign-up, purchase or paid plan without the exact cost first and the owner's
  yes.
- The standing rules in [handoff.md](handoff.md) apply too: before any download, say its size and licence; an
  administrator prompt means stop and ask; nothing from `~/.alankar/cache` or any binary is committed.

## The sequence

| # | Step | In short |
|---|---|---|
| 1 | Self-contained Alankar | One download, nothing else installed (current) |
| 2 | ESP32 and microcontrollers, full depth | Alankar compiled straight to the chips, with Wi-Fi, Bluetooth and sensors |
| 3 | README and learning docs | Install section, lessons and recipes for steps 1 and 2 |
| 4 | AI tools | `alankar new`, the rulebook, `alankar mcp` |
| 5 | Shared WebAssembly engine and docs website | One engine for the website's "try it", Studio and Mobile |
| 6 | ChatGPT "Alankar Coder" and offline AI providers | Alankar help inside ChatGPT, and AI with no internet |
| 7 | Big-software foundations | Modules, threads, SIMD, debugger, profiler, undo, plugins... |
| 8 | Pro media pillars | GPU compute, 2D/3D, colour, video, text, animation |
| 9 | Alankar Studio | The editor |
| 10 | Alankar Mobile | [plans/alankar-mobile.md](plans/alankar-mobile.md) |
| 11 | Templates | Ready-made starting projects |
| 12 | Flagship proof project | A motion graphics app on the level of After Effects |

## 1. Self-contained Alankar (current)

The plan and the owner's decisions: [plan-self-contained.md](plan-self-contained.md). The user installs one
thing: no Python, no Git, no Microsoft C++ Build Tools, no administrator rights.

Where it stands: Windows programs are built by Zig (clang, lld, MinGW-w64, the UCRT), with both full suites
passing. The Zig-against-Microsoft benchmarks found three slowdowns, all fixed in commit 927a1db (Windows' own
C functions, maths without errno, libsodium's AVX2), and the full comparison is being run again.

Still to do: the rest of the benchmarks, the private Python, prebuilt bridges at release, the Inno Setup
installer and the Linux tarball, pillars on demand, the offline bundle, packs and `alankar update`, and the
clean-machine test (VirtualBox with Windows' free evaluation image, and a fresh WSL distribution). It merges to
master only when both full suites, the benchmarks and the clean-machine test pass.

## 2. ESP32 and microcontrollers, full depth

**Today:** `alankar build for esp32` (and uno, pico, arduino) turns the program into an Arduino sketch that
arduino-cli compiles, and `alankar simulate --board esp32` runs it in Wokwi. Only part of Alankar works on a
board: numbers, text, maths, ifs, loops, taught sentences, waiting and the pins.

**The goal:** Alankar compiled straight to the chip by its own LLVM back end, with the board's whole range:
Wi-Fi, Bluetooth, pins, sensors, deep sleep and over-the-air updates.

- **RISC-V chips first: ESP32-C3, C6 and H2.** Standard LLVM already has RISC-V (`riscv32-esp-elf`, the
  `rv32imc` and `rv32imac` instruction sets), so the LLVM Alankar already uses compiles for them. These come first
  because they need no special compiler.
- **Then the Xtensa chips: the classic ESP32 and ESP32-S3,** through Espressif's LLVM, which adds the Xtensa
  back end (Apache-2.0 with the LLVM exception). Downloaded and pinned like every toolchain.
- **ESP-IDF** (Espressif's framework, Apache-2.0) for Wi-Fi, Bluetooth (BLE), the pins (digital, analogue, PWM,
  I²C, SPI, UART), sensors and deep sleep. Programs link with its libraries. Each feature gets plain sentences,
  checked so a sentence the chosen chip can't do is a mistake that names its line. For example, the H2 has no
  Wi-Fi, and the S2 has no Bluetooth.
- **`alankar run on esp32`** builds, flashes and shows the program's serial output in one step.
  - Flashing uses **espflash** (MIT or Apache-2.0), which may be used as a library or bundled.
  - **esptool is GPL-2.0.** It may only run as a separate tool, if at all: never linked or bundled into
    Alankar's programs.
  - The serial monitor is Alankar's own.
- **Wokwi without a board:** the simulator, as today, for every new chip and feature (Wi-Fi is simulated too).
  Wokwi's command-line runs need a token. Any limit or cost of Wokwi's plans is checked and brought to the owner
  first.
- **Over-the-air updates:** a program on a board can be replaced over Wi-Fi (ESP-IDF's OTA, two app partitions
  and a rollback), with a sentence to allow it and `alankar run on esp32 --over-wifi`.
- **The toolchain is downloaded on first use:** LLVM targets, Espressif's LLVM, ESP-IDF's libraries and
  espflash. Alankar shows the size, licence and pinned SHA-256 and asks first, like every pillar.
- **Arduino boards keep working:** Uno, Nano and the rest stay on arduino-cli as today, and the ESP32 path through
  arduino-cli stays until the direct path does everything it does.
- **Tests:** every new sentence in Wokwi in the test suite, the RISC-V output checked instruction by
  instruction, and a real board when the owner has one connected (never required).

## 3. README and learning docs

The README, lessons, cookbook and generated reference are written and tested: `tests/test_learning_docs.py`
builds and runs every example. To do:
- the README's install section after step 1 ("download one file and run it", with the download size, installed
  size and minimum PC);
- lessons and recipes for boards (step 2) and the AI tools (step 4).

The rules for writing them: [writing-docs.md](writing-docs.md).

## 4. AI tools

- **`alankar new`:** a new project with everything an AI assistant needs to write correct Alankar.
- **The rulebook:** the rules an AI follows to write correct Alankar, made from `alankar/ai/writer.py`, so it
  never drifts from the language.
- **`alankar mcp`:** an MCP server, so AI tools can check, build, run and test Alankar programs. There will also
  be a plan for using it remotely.

## 5. Shared WebAssembly engine and docs website

- **One WebAssembly engine:** Alankar's compiler and runtime built to WebAssembly once. The website's "try it"
  boxes, Studio (step 9) and Mobile (step 10) all use it.
- **The documentation website** uses `docs/learn`, `docs/cookbook` and `docs/reference` as they are (front matter,
  relative links, tested examples). Every example gets a "try it" box that runs in the browser with nothing
  installed.
- **Hosting:** a free static host. Any cost is brought to the owner first.

## 6. ChatGPT "Alankar Coder" and offline AI providers

- **"Alankar Coder" in ChatGPT:** a custom GPT built on the rulebook (step 4) that writes, explains and fixes
  Alankar. Making and publishing a GPT may need a paid ChatGPT plan: the exact cost goes to the owner first.
- **Offline AI providers:** Alankar's AI help, and programs that use AI, work with a model on the person's own
  computer, with no internet. Examples are llama.cpp (MIT) and Ollama (MIT). Models are chosen by licence, and
  each download shows its size and licence and asks first.

## 7. Big-software foundations

What large programs need, so the later steps can be written in Alankar itself:

- **Modules and packages:** a program in many files, and shared packages with versions.
- **Multithreading and a task scheduler:** work on every core, safely, with plain sentences.
- **SIMD and memory control:** vector instructions, and control over where memory comes from and when it goes,
  for speed-critical code.
- **A debugger:** pause, step and look at values, in Alankar's own words.
- **A profiler:** where a program spends its time, sentence by sentence.
- **Hot reload:** change a running program without restarting it.
- **An undo/redo engine:** any change to a program's data can be undone, as an editor needs.
- **Project files, autosave and crash recovery:** saving a project, keeping it safe while working, and getting it
  back after a crash.
- **A plugin system:** others can add to a program built in Alankar.
- **Scripting and expressions:** users of an Alankar program write small expressions or scripts inside it.

Each comes with speed tests against C++ where speed matters, under the 3% rule.

## 8. Pro media pillars

- **GPU compute and shaders:** Vulkan and DirectX 12, and CUDA, with Alankar compiled to SPIR-V (for Vulkan) and
  PTX (for NVIDIA) through LLVM.
- **2D canvas and vector drawing.**
- **A 3D scene:** meshes, cameras, lights, materials.
- **Images:** OpenImageIO (Apache-2.0) and OpenEXR (BSD-3-Clause).
- **Colour:** OpenColorIO (BSD-3-Clause).
- **Hardware video encoding and decoding:** NVIDIA, AMD and Intel through FFmpeg's LGPL build and each system's
  own interfaces.
- **Text:** HarfBuzz (MIT) and FreeType (under its FreeType licence, not the GPL option), including Hindi and
  other scripts that join letters.
- **An animation engine:** keyframes, easing and Bézier curves.
- **Tracking and stabilising:** OpenCV (Apache-2.0).
- **AI for video:** for example cutting out a subject, upscaling and removing noise, with models chosen by licence.
- **An audio timeline.**
- **A frame cache.**
- **OpenFX plugins** (BSD-3-Clause): the standard effect plugins, hosted by Alankar programs.

Each pillar is like today's: pinned downloads on first use, plain sentences, tests, and a speed test against C++.

## 9. Alankar Studio

The editor for writing, running and debugging Alankar, built on steps 5 and 7: the WebAssembly engine, the
debugger, the profiler and hot reload.

## 10. Alankar Mobile

Writing full Alankar programs on a phone, with AI help. The plan is written:
[plans/alankar-mobile.md](plans/alankar-mobile.md). It reuses the WebAssembly engine (step 5) and Studio
(step 9).

## 11. Templates

Ready-made starting projects for `alankar new`: a window app, a website, a game, a board program, a data tool, a
media app and others. Each one is built and tested by the test suite.

## 12. Flagship proof project: a motion graphics app

An app on the level of After Effects, written in Alankar, to prove that Alankar can build big professional
software. It has:
- layers, keyframes, effects and text;
- colour management, GPU rendering and a frame cache;
- export through hardware video encoding;
- plugins, undo, autosave and crash recovery.

It uses steps 7 and 8 throughout. It is its own design (its own name, look and files) and copies no existing
product.

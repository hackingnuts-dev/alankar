# Plan: the build sequence for 2027

**Release early, then keep releasing.** Alankar 0.1 ships publicly right after step 1 and its demo kit, and from
then on a release goes out whenever a step is finished and every test passes (see [Releases](#releases)).

**Status:** the owner's sequence, set on 2026-12-07 and replaced by this complete order on 2026-12-08. It replaces
the old queue in [handoff.md](handoff.md). The owner's approved master roadmap of 2026-12-08 is kept as it was
written in [plans/master-roadmap-2026-12-08.md](plans/master-roadmap-2026-12-08.md), and is merged in here. A step
isn't started until the step before it is finished, unless the owner says otherwise. Every size, time and cost here
is an estimate, to check again before the step starts.

**Where each step stands (2026-12-11):** each step, and the concept catalogue, has a status line: Done, Partly
done (with what's left) or Not started. Alankar 0.1.0 was released on 2026-12-10 and 0.1.1 on 2026-12-11; the
0.1.2 list is in [handoff.md](handoff.md).

## The hard rules, for every step

- **No capability lost.** Every feature, pillar and board that works today still works, the same way.
- **No speed lost over 3%.** `alankar bench` and each pillar's speed test are run before and after; no task gets
  more than 3% slower. A loss that can't be won back is brought to the owner before anything ships.
- **No GPL linked into Alankar programs.** A GPL tool may only run as a separate program, never linked or bundled
  into what Alankar builds. libstdc++ under the GCC Runtime Library Exception is accepted; FFmpeg stays LGPL-only.
- **Nothing paid or hosted without asking.** No sign-up, purchase, paid plan or hosting without the exact cost first
  and the owner's yes.
- **Every download pinned with SHA-256,** and its size and licence said before it is downloaded.
- **Safety limits** for anything on mains power, medical, vehicle and space uses: Alankar programs for them come
  with the limits written down and checked, and never present themselves as certified.
- **Brain and body interfaces are read-only:** Alankar reads them, never stimulates or writes to them, and never
  controls an implant.
- **Never bypassing locks or security:** no jailbreaks, no defeating copy protection, firmware signing or account
  locks, on any device.
- **Test results are always reported with proof:** the output file's timestamp, the commit in the run's first
  lines, and the pass, fail and skip counts.
- The standing rules in [handoff.md](handoff.md) apply too: an administrator prompt means stop and ask; nothing from
  `~/.alankar/cache` or any binary is committed.

## Releases

**0.1, right after step 1 and the demo kit:**
- the Windows installer and the Linux package on GitHub Releases, each with its SHA-256 checksum, signed with the
  owner's minisign key;
- a changelog, and a "known limits" page;
- install instructions in the README;
- GitHub issue forms for bugs and ideas.

**Before 0.1 is published, the release page's draft is shown to the owner, and nothing is published until the
owner says OK.**

**Then:** a release whenever a step is finished and every test passes, roughly every 2 to 4 weeks:
- semantic versions;
- a stable channel and a preview channel, and `alankar upgrade`, which updates Alankar itself (as Deno's and Bun's
  do). `alankar update hello.alk` stays what it is: it updates a program's packages.

**From 0.1 on, users are protected:**
- existing programs keep working;
- anything being replaced gives a deprecation warning for at least one release first;
- `alankar migrate` rewrites old programs to the new way automatically.

**Signing and notices,** for every release:
- **Signing:** the owner's minisign key (Ed25519; its public key is `alankar/toolchain/alankar-signing.pub`, key
  number 3158CAE1E2DD2F8B). Alankar checks signatures with the libsodium it already ships (Ed25519, and BLAKE2b
  for pre-hashed signatures), and a release is refused if any secret key is in the repository or the release.
  The installer is code-signed separately (see [Code-signing the installer](#code-signing-the-installer)).
- **Notices:**
  - THIRD_PARTY_NOTICES.md (written in step 1: what each release carries, with Microsoft's redistribution terms);
  - FreeType under the FTL, and espflash under Apache-2.0;
  - no NVIDIA SDK files in the repository;
  - an SBOM at each release.

## Code-signing the installer

**Status: Not started.** Today the installer isn't code-signed, so Windows SmartScreen may warn about an unknown
publisher (the known limits say so).
- Apply to SignPath, which is free for open-source projects.
- Never create a Microsoft Artifact Signing account without asking the owner: its billing starts when the account
  is created.

## Alankar Pro (paid features)

**Status: Not started; planning only.** Nothing is built, and nothing is sold, until the owner decides the open
questions below.

- **Open core.** Everything already released stays under Apache 2.0, free forever, and is never taken back.
- **The paid features are a separate, private add-on:**
  - not in the public repository;
  - under a proprietary licence owned by Alankar Sharma.
- **Licence keys work offline:**
  - each key is signed with a separate Pro key, never the release key;
  - Alankar checks the signature on the computer, with no phoning home.
- **A locked feature shows a screen:** "🔒 Alankar Pro feature: contact Alankar Sharma to unlock".
- **Payments:** the owner handles them outside Alankar, for now.
- **Beginner features stay free:** the core language, Studio, Ask AI and the connector.
- **Pro never slows or breaks a free feature.** The hard rules apply, and the free suites and benchmarks run
  without the add-on.
- **No GPL**, in the add-on as everywhere else.
- **Open questions for the owner:**
  - which features are Pro;
  - which contact email the locked screen shows.
- **Before selling:** a short legal check of the licence agreement and of taxes.

## The concept catalogue: every system design and embedded design concept

**Status: Partly done.** The catalogue itself is built: 265 concepts in 33 areas, its page, and the test that keeps
the page up to date. Left: every concept's five parts. None is complete yet, and 10 have some parts (in peripherals
and buses, low power, protocols, and debugging and testing). They are built with steps 2, 3, 9 and 10.

A living catalogue of every well-known system design and embedded design concept, each made part of Alankar. Its
page, [concept-catalogue.md](concept-catalogue.md), shows which are complete. It is made from
[concept-catalogue.toml](concept-catalogue.toml), and a test fails if the page is out of date. A concept found
missing is added.

**Each concept gets five parts**, and is complete only with all of them:
1. a building block built into Alankar;
2. plain-English sentences;
3. a runnable example, tested, and a template where one fits;
4. a simulation that shows it working, and failing;
5. a docs page with its trade-offs.

**Embedded design, built with steps 2 and 3:**
- program structures and statecharts;
- RTOS (FreeRTOS, Zephyr) and scheduling;
- real-time timing;
- memory and DMA;
- peripherals and buses;
- HAL, BSP and bootloaders;
- low power;
- reliability (watchdogs, fault handling);
- secure boot and A/B OTA;
- control and DSP (PID, Kalman, FOC, FFT);
- protocols (Modbus, CANopen, MQTT, CoAP, BLE, LoRaWAN, Matter);
- concurrency;
- debugging and testing (JTAG/SWD, Renode, QEMU, Wokwi, hardware-in-the-loop);
- hardware design;
- safety-standard checks (MISRA-style, IEC 61508, ISO 26262, DO-178C, IEC 62304). Alankar checks against a
  standard's rules; certification stays separate;
- the product lifecycle.

**System design, built with steps 9 and 10:**
- scaling and load balancing;
- caching;
- replication and sharding;
- consistency models (CAP, PACELC);
- consensus (Raft, Paxos) and clocks;
- distributed transactions (2PC, sagas, outbox);
- messaging, event sourcing and CQRS;
- architecture styles;
- APIs;
- resilience patterns;
- data structures at scale (Bloom filters, HyperLogLog, CRDTs, Merkle trees);
- batch and stream processing;
- storage;
- operations and SLOs;
- multi-region and disaster recovery;
- security;
- 10 classic case studies, as working templates (the owner's list): a URL shortener, chat, a news feed, video
  streaming, ride sharing, payments, a search engine, notifications, a distributed cache, and a key-value store.

Every concept the master roadmap names is in [concept-catalogue.toml](concept-catalogue.toml) (for example cache
stampedes, MVCC, Snowflake IDs, gossip, erasure coding, TrustZone, Zigbee and Thread, energy harvesting).

The hard rules apply to every concept. In particular, the safety limits apply wherever a concept touches mains
power, medical, vehicle or space uses.

## The sequence

| # | Step | In short |
|---|---|---|
| 1 | Self-contained Alankar, then a demo kit | One download, nothing else installed; five demos; then 0.1 |
| 2 | ESP32 and microcontrollers | Alankar compiled straight to the chips, with Wi-Fi, Bluetooth and sensors |
| 2b | Alankar for Unreal Engine | A plugin, a live link to the editor, and "Ask AI: build it in Unreal" |
| 3 | Every hardware family and component | Six levels: chips, FPGAs, a parts library, circuits, appliances, lab instruments |
| 4 | README and learning docs | 10 lessons, the generated reference, the cookbook, every example tested |
| 5 | AI tools and the connector | `alankar new`, the rulebook, `alankar mcp` |
| 6 | WebAssembly engine and docs website | A direct WebAssembly back end, and "try it" in the browser |
| 7 | ChatGPT/Codex plugin and offline AI providers | A skills-only plugin first, and AI with no internet |
| 8 | Every kind of database | One sentence family, native clients, safe queries |
| 9 | Big-software foundations | Modules, threads, SIMD, debugger, profiler, undo, plugins... |
| 10 | Large-scale and distributed apps | Million-line codebases, async networking, queues, observability |
| 11 | Supercomputers and new computers | MPI, GPU clusters, quantum circuits, neuromorphic and edge AI |
| 12 | AI builder | Networks, self-training, LLMs and chat assistants, in plain English |
| 13 | Pro media pillars | GPU compute, 2D/3D, colour, video, text, animation |
| 14 | Big games on Windows and Linux | A renderer, ECS, physics, multiplayer; a complete 3D game as proof |
| 15 | Alankar Studio | The IDE, with an AI panel |
| 16 | Alankar Mobile | [plans/alankar-mobile.md](plans/alankar-mobile.md) |
| 17 | Templates | Ready-made starting projects for every kind of software |
| 18 | An After Effects-class app | Its own name and design |
| 19 | A self-improving AI assistant | Built in Alankar, with locks it can never change itself |
| 20 | Operating systems | Desktop, then mobile in stages, on open devices only |

## 1. Self-contained Alankar, then a demo kit

**Status: Done.** Released as Alankar 0.1.0 on 2026-12-10. The rest of this section is how it was planned.

The plan and the owner's decisions: [plan-self-contained.md](plan-self-contained.md). The user installs one
thing: no Python, no Git, no Microsoft C++ Build Tools, no administrator rights.

Where it stands: Windows programs are built by Zig (clang, lld, MinGW-w64, the UCRT), with both full suites
passing. The Zig-against-Microsoft benchmarks found three slowdowns, all fixed in commit 927a1db (Windows' own
C functions, maths without errno, libsodium's AVX2). The private Python, prebuilt bridges (OpenCASCADE, whisper.cpp
and Microsoft's C++ runtime inside the Windows release), the Inno Setup installer and the Linux tarball are done;
see [handoff.md](handoff.md).

Done since: pillars on demand, the offline bundle, Alankar's own signature check (libsodium), and the VS Code
extension finding the installed Alankar, the owner's signing key (the public key only is in the repository), signed
packs and `alankar upgrade` (with each version in a folder of its own), and the demo kit (`examples/demos`,
`alankar demos`, `docs/what-is-alankar.md`). Still to do: the releases built again with them, and the
clean-machine test (VirtualBox with Windows' free evaluation image, and fresh WSL
distributions). It merges to master only when both full suites, the benchmarks and the clean-machine test pass.

**Then the demo kit,** before 0.1:
- a friendly README;
- five demos, each under 50 lines, in `examples/demos/`:
  - a desktop app;
  - an AI program on the graphics card;
  - a small website;
  - a speed chart against C++;
  - a 3D model, or a robot or ESP32 simulation;
- a script that runs them all;
- a one-page "what is Alankar" summary.

Honest claims only: every number and promise in them is measured or tested, with how.

## 2. ESP32 and microcontrollers, full depth

**Status: Not started.** Today's path through arduino-cli and Wokwi, below, came before this plan.

**Today:** `alankar build for esp32` (and uno, pico, arduino) turns the program into an Arduino sketch that
arduino-cli compiles, and `alankar simulate --board esp32` runs it in Wokwi. Only part of Alankar works on a
board: numbers, text, maths, ifs, loops, taught sentences, waiting and the pins.

**The goal:** Alankar compiled straight to the chip by its own LLVM back end, with the board's whole range:
Wi-Fi, Bluetooth, pins, sensors, deep sleep and over-the-air updates.

- **RISC-V chips first: the ESP32-C3, then the C6 and H2** (the owner's decision, 2026-12-08). Standard LLVM
  already has RISC-V (`riscv32-esp-elf`, the `rv32imc` and `rv32imac` instruction sets), so the LLVM Alankar
  already uses compiles for them. These come first because they need no special compiler.
  - The C3 comes first, on its own, through standard LLVM.
  - The C6 and H2 follow.
  - Check llvmlite's LLVM version against the ESP toolchain's.
- **Then the Xtensa chips: the classic ESP32 and ESP32-S3,** through Espressif's LLVM, which adds the Xtensa
  back end (Apache-2.0 with the LLVM exception). Downloaded and pinned like every toolchain. Alankar hands these
  chips its program as textual LLVM IR, which Espressif's LLVM then compiles.
- **ESP-IDF** (Espressif's framework, Apache-2.0) for Wi-Fi, Bluetooth (BLE), the pins (digital, analogue, PWM,
  I²C, SPI, UART), sensors and deep sleep. Programs link with its libraries, through layers modelled on esp-rs.
  Each feature gets plain sentences, checked so a sentence the chosen chip can't do is a mistake that names its
  line. For example, the H2 has no Wi-Fi, and the S2 has no Bluetooth.
- **`alankar run on esp32`** builds, flashes and shows the program's serial output in one step.
  - Flashing uses **espflash**, used under Apache-2.0, which may be used as a library or bundled.
  - **esptool is GPL-2.0.** It may only run as a separate tool, if at all: never linked or bundled into
    Alankar's programs.
  - The serial monitor is Alankar's own.
- **Wokwi without a board:** the simulator, as today, for every new chip and feature (Wi-Fi is simulated too).
  Wokwi's command-line runs need a token: the user's own token. Its free plan has 50 CI simulation minutes a month.
  Any other limit or cost of Wokwi's plans is checked and brought to the owner first.
- **Over-the-air updates:** a program on a board can be replaced over Wi-Fi (ESP-IDF's OTA, two app partitions
  and a rollback), with a sentence to allow it and `alankar run on esp32 --over-wifi`.
- **The toolchain is downloaded on first use:** LLVM targets, Espressif's LLVM, ESP-IDF's libraries and
  espflash. Alankar shows the size, licence and pinned SHA-256 and asks first, like every pillar.
- **Arduino boards keep working:** Uno, Nano and the rest stay on arduino-cli as today, and the ESP32 path through
  arduino-cli stays until the direct path does everything it does.
- **Tests:** every new sentence in Wokwi in the test suite, the RISC-V output checked instruction by
  instruction, and a real board when the owner has one connected (never required).
- **The concept catalogue's embedded half** is built with steps 2 and 3: every embedded design concept, each with
  its five parts ([the catalogue](#the-concept-catalogue-every-system-design-and-embedded-design-concept)).

## 2b. Alankar for Unreal Engine

**Status: Not started.** Added by the owner on 2026-12-17. It comes after 0.1.5 and step 2, and before step 3
(numbered 2b so every other step keeps its number).

**The goal:** the owner tells the AI in Alankar Studio to build anything in Unreal Engine, and it builds it.

**Rules,** on top of [the hard rules](#the-hard-rules-for-every-step):
- **Only the chosen project.** Studio works only on the Unreal project the owner opens and chooses in Studio. It
  never looks for, opens or changes any other project.
- **A test project of its own.** Development and tests use a brand-new, empty Unreal test project made for this
  work, never any other project on this PC.
- **The EULA first.** Before any building, read the current Unreal Engine EULA and give the owner a summary of
  what it allows and what it requires (for a plugin, for sharing it, and for games made with it), then wait for
  an OK.
- **Apache 2.0, no Unreal code.** The plugin stays Apache 2.0 and copies no Unreal code. It is built against the
  engine the owner has installed, and ships none of Epic's files.
- **The C++ tools.** Building the plugin needs Visual Studio's C++ tools. Check what is installed first, against
  what the chosen Unreal version asks for. Ask before any download, with its size and licence.
- **Local only.** The link between Studio and Unreal listens on 127.0.0.1 only, never on the network or the
  internet, with a key made for each session.

**1. The Unreal plugin.**
- Installed from Studio into any project the owner chooses, and removed the same way. It adds nothing outside
  that project's Plugins folder.
- It runs Alankar programs compiled to native code, by Alankar's own compiler; nothing is interpreted.
- Plain-English sentences for actors, spawning, input, movement, the camera, collisions, sounds, UI, health and
  score. Each is checked when the program is built, with the usual plain messages.

**2. A live link between Studio and the open Unreal editor,** over the local-only connection above.
- Alankar can create and change levels, actors, lights, materials, sounds, UI and game rules.
- Each change is one step in Unreal's own undo history, so Unreal's Undo works on it too.

**3. "Ask AI: build it in Unreal".**
- The AI (Claude, OpenRouter or a local model) plans the request, writes Alankar code and builds it through the
  link. As with Ask AI today, it is off by default, the model and cost are shown before anything is sent, and no
  AI-written code runs without Run.
- Every change goes through the review window (Apply all / Apply selected / Reject), and every change can be
  undone.
- The project is backed up before each AI build, and Studio can restore that copy.
- The AI play-tests with screenshots (of the Unreal window only) and fixes problems as Fix with AI does; each
  fix goes through the review window again.

**4. Assets.**
- Unreal's built-in shapes and starter content, and the owner's own files.
- Free assets from elsewhere only after asking, with each one's size and licence.
- Later: a link to Blender and ComfyUI for making models and textures, each with its own plan and OK.

**Before it starts:** like every pillar, a short plan (what it adds, examples, hardware, downloads with size,
licence and SHA-256, time) and the owner's OK. Each part can be its own release.

## 3. Every hardware family and component

**Status: Not started.**

Six levels, each with plain sentences, pinned toolchains and tests:

1. **Compile and flash** for STM32, RP2040, AVR and SAMD, Teensy, nRF52 and nRF53, MSP430, PIC, Raspberry Pi,
   BeagleBone, x86, ARM64 (Apple M-series, Snapdragon, MediaTek) and RISC-V.
2. **FPGAs and CPLDs** (Xilinx/AMD, Intel/Altera, Lattice): Alankar translated to Verilog, built with Yosys and
   nextpnr; or the vendors' free tools, run separately and only with the user's consent.
3. **A tested parts library:** one description file per sensor, actuator, display, radio, memory or power chip,
   from which the plain-English sentences for it are generated. Each part is tested in Wokwi, Renode or QEMU, and
   on real hardware where possible. It is open to contributions, each checked before it is accepted.
4. **Circuit design for passive and discrete parts:** working out values, ngspice simulation, heat, power and
   safety margins, a bill of materials, and schematic and PCB files in open formats.
5. **Appliances** (washing machines, TVs, smart-home devices, drones), **only through official routes:** open
   firmware, the makers' SDKs, Matter, Thread and Zigbee, infrared, home-automation APIs, or the user's own
   controller board. Never bypassing locks.
6. **Research and lab hardware:** instrument control through SCPI, VISA and LXI, data recording, simulation on the
   science pillar, and digital twins.

The first wave covers the most common parts; more are added continuously.

The safety limits in the hard rules apply throughout: mains power, medical, vehicle and space uses.

With step 2, this step finishes the embedded half of
[the concept catalogue](#the-concept-catalogue-every-system-design-and-embedded-design-concept): hardware design,
safety-standard checks and the product lifecycle are built here.

## 4. README and learning docs

**Status: Partly done.** The README (with its install section for 0.1.1), the generated reference, the cookbook
and the tested examples are done. Left: the 10 lessons, and lessons for boards (steps 2 and 3) and the AI tools
(step 5).

The README, lessons, cookbook and generated reference are written and tested: `tests/test_learning_docs.py`
builds and runs every example. To do:
- 10 lessons;
- the generated reference and the cookbook, kept up to date;
- every example tested;
- the README's install section after step 1 ("download one file and run it", with the download size, installed
  size and minimum PC);
- lessons and recipes for boards (steps 2 and 3) and the AI tools (step 5).

The rules for writing them: [writing-docs.md](writing-docs.md).

## 5. AI tools and the connector

**Status: Partly done.** The local part (`alankar new`, `alankar rulebook`, and `alankar mcp` over stdio, with runs
sandboxed after a yes) is done and released in 0.1.1. It has been tried with Claude Code and Claude Desktop. Left:
the remote connector for claude.ai and ChatGPT (Streamable HTTP). It needs hosting, so ask the owner first.

- **`alankar new`:** a new project with everything an AI assistant needs to write correct Alankar.
- **`alankar rulebook`:** the rules an AI follows to write correct Alankar, made from `alankar/ai/writer.py`, so it
  never drifts from the language.
- **`alankar mcp`:** one MCP server, built on the official MCP Python SDK, with two transports:
  - stdio, for Claude Code, Claude Desktop, Codex and VS Code;
  - Streamable HTTP, for claude.ai and ChatGPT.
- **Its tools, for AI assistants:** read the reference, write, check, build, run in a sandbox, test, and package
  for Windows, Linux, the web, phones and boards.
- **Local use** asks the person's permission before anything runs.
- **A remote version** runs every request in an isolated sandbox, and is set up only after asking the owner
  (hosting costs).
- **Order (the owner, 2026-12-09):** the local part (stdio, `alankar new`, `alankar rulebook`, runs sandboxed with
  permission prompts) comes right after the 0.1 release, before steps 2 and 3. The remote version (Streamable HTTP)
  stays for later.
- **The local part:** released in 0.1.1 (it was built on the `mcp` branch). See
  [docs/ai-assistants.md](ai-assistants.md).
  - Phones aren't a target yet (step 16): `package` says so, and offers the web.
  - The sandbox is a Windows AppContainer with a job object, and Landlock on Linux.

## 6. WebAssembly engine and docs website

**Status: Not started.**

- **One WebAssembly engine:** built once. The website's "try it" boxes, Studio (step 15) and Mobile (step 16) all
  use it.
  - A direct WebAssembly back end, with no LLVM (llvmlite cannot run in a browser), and the Python front end
    running in Pyodide, for the browser and the phone.
  - LLVM stays for native builds.
  - The front end is kept separate from all the back ends.
- **The documentation website** uses `docs/learn`, `docs/cookbook` and `docs/reference` as they are (front matter,
  relative links, tested examples). Every example gets a "try it" box that runs in the browser with nothing
  installed.
- **Hosting:** a free static host. Any cost is brought to the owner first.

## 7. ChatGPT/Codex plugin and offline AI providers

**Status: Partly done.** Offline AI is done in Studio: Ask AI works with a model on the person's own computer,
through Ollama or LM Studio (released in 0.1.1). Left:
- the ChatGPT/Codex plugin;
- offline AI for programs that use AI;
- offline AI on the phone (with step 16).

- **The ChatGPT/Codex plugin,** built on the rulebook (step 5), to write, explain and fix Alankar. Custom GPTs
  retire on 11 December 2026, so it is not a custom GPT.
  - First, a skills-only plugin, which costs $0.
  - Later, a remote MCP plugin, only after asking the owner. It needs public HTTPS hosting, sandboxing, individual
    verification and OpenAI's review.
- **Offline AI providers:** Alankar's AI help, and programs that use AI, work with a model on the person's own
  computer, with no internet: Ollama, LM Studio, or any OpenAI-compatible server (llama.cpp's among them). Models
  are chosen by licence, and each download shows its size and licence and asks first.
- **Offline AI on the phone** (for step 16):
  - Apple Foundation Models and Gemini Nano, with llama.cpp as the fallback;
  - Apache-2.0 models only (not Qwen2.5-Coder-3B).

## 8. Every kind of database

**Status: Not started.**

- **Every kind:**
  - SQL: PostgreSQL, MySQL, MariaDB, SQL Server, Oracle, SQLite;
  - NoSQL document, key-value, wide-column and graph: MongoDB, Redis/Valkey, Cassandra, Neo4j;
  - vector: pgvector, Qdrant, Milvus, Chroma, and a built-in FAISS/hnswlib index;
  - time-series: TimescaleDB, InfluxDB, QuestDB;
  - in-memory;
  - embedded: SQLite, DuckDB, LMDB, RocksDB;
  - cloud and serverless: DynamoDB, Firestore, Cosmos DB, Neon, Supabase, Turso;
  - NewSQL: CockroachDB, TiDB, YugabyteDB, through the Postgres and MySQL protocols;
  - multi-model;
  - columnar and OLAP: DuckDB, ClickHouse, Arrow/Parquet;
  - object storage of Alankar records;
  - spatial and GIS: PostGIS, SpatiaLite, GEOS/PROJ/GDAL.
- **One sentence family** for all of them.
- **Native wire-protocol clients, written in Alankar,** with no GPL client libraries.
- **Values always sent separately from queries** (never pasted into the query text).
- Transactions, connection pooling and streaming of large results.
- **Migrations** that show their plan first, before changing anything.
- **Secrets in the system's keychain,** never in the program.
- **`alankar db`:** a command for looking at and working with databases.
- **Local test servers** only with the user's consent.
- **Storage-engine building blocks** (pages, B-trees, LSM trees, a write-ahead log, indexes, a query planner), and
  a cookbook project that builds a small database.

## 9. Big-software foundations

**Status: Not started.** A debugger for the command line (`alankar debug`) and for VS Code came before this plan.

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

The system design half of [the concept catalogue](#the-concept-catalogue-every-system-design-and-embedded-design-concept)
starts here: the data structures at scale, storage, APIs and resilience patterns that steps 9 and 10 need.

## 10. Large-scale and distributed apps

**Status: Not started.**

- Codebases of a million lines.
- Async networking; gRPC and HTTP.
- Message queues: Kafka, NATS and RabbitMQ.
- OAuth and OpenID Connect.
- OpenTelemetry.
- Containers and Kubernetes, with any cost shown first.
- Load tests and chaos tests.
- **The system design half of the concept catalogue is finished here**, with the ten classic case studies as working
  templates ([the catalogue](#the-concept-catalogue-every-system-design-and-embedded-design-concept)).

## 11. Supercomputers and new computers

**Status: Not started.**

- **MPI and GPU clusters.**
- **Quantum circuits,** written out as OpenQASM 3. Free simulators by default; a cloud quantum computer only with
  the owner's account, and its cost shown first.
- **Annealing and photonic computers,** through their SDKs.
- **Neuromorphic chips,** through Lava.
- **Edge AI accelerators** (Coral, Jetson, NPUs).

## 12. AI builder

**Status: Not started.**

- **Neural networks in plain English:** dense, convolutional, recurrent, transformer and graph networks.
- **AI inside apps:** desktop, web, mobile and embedded.
- **Self-training:** continual and online learning, reinforcement learning, self-play and AutoML, with automatic
  tests that reject a model that is worse than the one before.
- **LLMs:** tokenizers; training from scratch at small and medium size; LoRA and QLoRA fine-tuning; quantization;
  fast inference; training on many GPUs.
- **Full chat-assistant apps:** streaming, memory, RAG with vector databases (step 8), tools, voice and images,
  with local or cloud models.
- **Evaluation, red-teaming and model cards.**
- **Licence tracking** for every dataset and every set of weights.

## 13. Pro media pillars

**Status: Not started.**

- **GPU compute and shaders:** Vulkan and DirectX 12, and CUDA, with Alankar compiled to SPIR-V (for Vulkan) and
  PTX (for NVIDIA) through LLVM.
- **2D canvas and vector drawing.**
- **A 3D scene:** meshes, cameras, lights, materials.
- **Images:** OpenImageIO (Apache-2.0) and OpenEXR (BSD-3-Clause).
- **Colour:** OpenColorIO (BSD-3-Clause).
- **Hardware video encoding and decoding:** NVIDIA, AMD and Intel through FFmpeg's LGPL build and each system's
  own interfaces (NVIDIA through its MIT-licensed headers and the installed driver).
- **Text:** HarfBuzz (MIT) and FreeType (under its FreeType licence, not the GPL option), including Hindi and
  other scripts that join letters.
- **An animation engine:** keyframes, easing and Bézier curves.
- **Tracking and stabilising:** OpenCV (Apache-2.0).
- **AI for video:** for example cutting out a subject, upscaling and removing noise, with models chosen by licence.
- **An audio timeline.**
- **A frame cache.**
- **OpenFX plugins** (BSD-3-Clause): the standard effect plugins, hosted by Alankar programs.

Each pillar is like today's: pinned downloads on first use, plain sentences, tests, and a speed test against C++.

## 14. Big games on Windows and Linux

**Status: Not started.**

- A Vulkan and DirectX 12 renderer.
- An entity-component system (ECS).
- Physics under a permissive licence (for example Jolt, MIT).
- 3D audio, and gamepads.
- glTF models.
- Multiplayer.
- A game editor inside Alankar Studio.
- Builds ready for Steam.

**The proof:** a complete 3D multiplayer game.

## 15. Alankar Studio

**Status: Partly done.** Alankar Studio for Windows was released in 0.1.1: write a program and press Run, the
checker's mistakes in plain English, the demos, and Ask AI with online and offline models. Left, for the full IDE:
- the debugger (the 0.1.2 list starts one for beginners);
- the profiler;
- hot reload;
- Studio for Linux.

The IDE for writing, running and debugging Alankar, built on steps 6, 9 and 13: the WebAssembly engine, the
debugger, the profiler and hot reload, and the media pillars, so it is also their first big test. It has an AI
panel, with online and offline agents (step 7).

## 16. Alankar Mobile

**Status: Not started.** The plan is written.

Writing full Alankar programs on an iPhone or an Android phone, with AI help. The plan is written:
[plans/alankar-mobile.md](plans/alankar-mobile.md).
- Programs run on the phone through the WebAssembly engine (step 6), with Studio (step 15).
- The phone can also be a screen for the PC.
- An optional cloud build: off by default, its cost shown first.
- Offline AI: Apple Foundation Models and Gemini Nano, with a llama.cpp fallback, and Apache-2.0 models only (see
  step 7).
- The App Store's and Google Play's rules for apps that run code are checked first.

## 17. Templates

**Status: Not started.**

Ready-made starting projects for `alankar new`, for every kind of software: a window app, a website, a game, a
board program, a data tool, a media app and others. Each one is built and tested by the test suite.

## 18. An After Effects-class app

**Status: Not started.**

An app on the level of After Effects, written in Alankar, to prove that Alankar can build big professional
software. It has:
- layers, keyframes, effects and text;
- colour management, GPU rendering and a frame cache;
- export through hardware video encoding;
- plugins, undo, autosave and crash recovery.

It uses steps 9 and 13 throughout. It is its own design (its own name, look and files) and copies no existing
product.

## 19. A self-improving AI assistant, built in Alankar

**Status: Not started.**

**What it does:** it finds its own weaknesses, and proposes changes: to its data, by fine-tuning, to its prompts,
to its tools, or to its own code. It trains and tests each change in an isolated sandbox. A change must pass an
evaluation gate: worse on any safety test means it is rejected. Then it is released, with automatic rollback.

**Locks it can never change itself:**
- budgets for compute, money and time;
- no new permissions, resources or network access, and no change to its own tests or its gate, without the owner's
  approval;
- automatic releases only within limits the owner sets;
- full logs, an off switch, and rollback to any version.

## 20. Operating systems

**Status: Not started.** The existing operating-system plan and `examples/alankar_os` came before this plan.

- **Desktop,** as in the existing operating-system plan ([bare-metal.md](bare-metal.md) and
  `examples/alankar_os`): booting on a virtual machine, memory and processes, files, drivers, windowing, and
  Alankar apps.
- **Then mobile, in stages:**
  1. the ARM64 target;
  2. booting on QEMU's ARM64 machine;
  3. a Raspberry Pi;
  4. an open phone, such as a PinePhone;
  5. a full phone experience: a touch interface, a launcher, notifications, power saving, permissions and an app
     store.
- **A faster first route:** an Alankar interface on the Linux kernel (like Ubuntu Touch).
- **Open devices only,** since ordinary phones lock their bootloaders.

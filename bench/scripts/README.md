# Zig against Microsoft: the comparison scripts

These scripts compare the Alankar programs built by Zig (the default) with the same programs built by Microsoft's
tools (`ALANKAR_TOOLCHAIN=msvc`). The two builds run **in turn**, one after the other, run by run, so that a core
that warms up or a busy moment costs both alike. Separate runs, one after the other, were found too noisy for a 3%
limit.

Run them from the repository with its virtual environment, for example
`.venv/Scripts/python bench/scripts/interleaved.py 30 robotics`.

Each script writes its programs and results in `bench/scripts/out/`, which Git ignores. Each prints Markdown rows:

- Zig's time and Microsoft's;
- Zig's difference (+ means Zig is slower);
- whether it is within 3%;
- whether both found the same answers:
  - **identical:** the same text;
  - **same work:** the speed test's own check passed, with numbers within 1e-9;
  - **DIFFERENT.**

| Script | What it times |
| --- | --- |
| `interleaved.py RUNS PILLAR ...` | Each kind of work in a pillar's speed test. Only for pillars with `time_kinds`: system, robotics, music, documents, maps, healthcare, automation, signals, scheduling, security, cloud, vision and speech. |
| `others_turns.py RUNS games media ai` | Games and media frames, with the same-picture check, and ai's training time, with its accuracy. |
| `web_turns.py ROUNDS SECONDS` | The booking website's requests a second, built three ways (see `bridge_split.py`). |
| `two_ways.py NAME [RUNS]` | A whole program from `bench/`, start to finish: science (`passes`), `design` and the six core tasks. |
| `bridge_split.py PILLAR RUNS [WAY ...] [--source P.alk]` | Where a slowdown is. It builds the pillar three ways: all Zig; Zig with the bridge's C compiled by `cl`; all Microsoft. A way `name=-flag ...` adds clang settings for the pillar's bridge only. `--source` times another program instead, such as `signals_events.alk` (events alone, without naming sounds, which the `cl` bridge can't do when Zig links it). |
| `imports.py PROGRAM.exe` | What a program imports, with the C runtime's functions listed. |
| `process_costs.py RUNS FOLDER P.exe ...` | Page faults, and kernel against user time, for programs run in turn. |
| `ask_ai_bench.py lmstudio\|ollama MODEL [--guide short\|full] [--no-run]` | Not Zig against Microsoft: Studio's Ask AI with a model on this computer (free; Claude and OpenRouter are refused) on five fixed requests (a sum, a times table, an average of typed marks, a sorted list, primes from a taught sentence). For each: the seconds, the tries, the mistakes left, and, unless `--no-run`, whether the program shows the right answer. Load the model in LM Studio first, with a context of at least 32768. |
| `c_two_ways.py FILE.c [--data PILLAR] [--lib NAME]` | Builds a small C program the way Alankar's Zig builds link C, and with `cl /O2 /MT`, and runs both: `crt_speed.c` (memcpy, memset, strlen, memcmp and malloc), `ctype_probe.c` (Windows' character classes), `cos_speed.c` (cos and log10), `signals_parts.c` (the real signals bridge, each step of events timed: `--data signals --lib winmm --lib ole32`). |
| `which_zig_gives.py` | Which of `ucrtbase.dll`'s functions Zig puts into a program from its own code. |

The results and what was fixed are in [docs/handoff.md](../../docs/handoff.md). The investigation brief is
[docs/plans/zig-vs-msvc-investigation.md](../../docs/plans/zig-vs-msvc-investigation.md).

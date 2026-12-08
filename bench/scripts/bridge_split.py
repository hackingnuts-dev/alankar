"""Where a pillar's Zig slowdown is: its speed test's Alankar program built several ways, run in turn, timed by the
program's own timer, fastest of RUNS for each kind of work.

    python bench/scripts/bridge_split.py PILLAR RUNS [WAY ...] [--source PROGRAM.alk]

--source: time another program that uses the pillar instead of its speed test (e.g. signals_events.alk: events
alone, without naming sounds, which a bridge compiled by cl can't do when Zig links it).

The ways (all three if none are given):
    zig            as Alankar builds it now
    zig_clbridge   Zig links, but the pillar's bridge C is compiled by Microsoft's compiler
    msvc           all Microsoft (ALANKAR_TOOLCHAIN=msvc)
    NAME=-flag...  as zig, with these clang settings added for the pillar's bridge C only

Works for a pillar whose bridge has FLAGS and bridge_object() and whose speed test prints its times first (robotics,
signals, maps, healthcare and others). Each way's facts are compared with msvc's: "identical" (the same text),
"same work" (the speed test's own check, numbers within 1e-9) or "DIFFERENT".
"""
import importlib
import subprocess
import sys
from pathlib import Path

from common import BENCH, cl_bridge_code, out, pct, run_python

args = sys.argv[1:]
source = BENCH / f"{args[0]}.alk"
if "--source" in args:   # (another program: it prints "kind milliseconds" lines, then its facts)
    at = args.index("--source")
    source = Path(args[at + 1]).resolve()
    del args[at:at + 2]
pillar, runs = args[0], int(args[1])
ways = args[2:] or ["zig", "zig_clbridge", "msvc"]
if "msvc" not in ways:
    ways.append("msvc")
work = out(f"split-{pillar}" + ("" if source.parent == BENCH else f"-{source.stem}"))
module = importlib.import_module(f"alankar.tools.bench_{pillar}")
build_line = ("from alankar.tools.bench import build_alankar; from pathlib import Path\n"
              f"build_alankar(Path(r'{source}'), Path(r'{{exe}}'))\n")


def parse(printed: str):
    """The speed test's own parse for its own program; for another, each "kind number" line until the first that
    isn't one, then the facts."""
    if source.parent == BENCH:
        return module.parse(printed)
    times, lines = {}, printed.replace("\r\n", "\n").strip().splitlines()
    for at, line in enumerate(lines):
        kind, _, value = line.partition(" ")
        try:
            times[kind] = float(value)
        except ValueError:
            return times, lines[at:]
    return times, []


def with_flags(flags: list[str]) -> str:
    """Python that adds flags to Zig's clang settings while a file of this pillar's bridge is compiled."""
    return ("import alankar.bridges.build as b, alankar.backend.zig_windows as zw\n"
            "original = b._compile_with_zig\n"
            "def tried(source, *rest, **named):\n"
            f"    if 'bridges' in source.parts and {pillar!r} in source.parts:\n"
            f"        keep = zw.COMMON; zw.COMMON = keep + {flags!r}\n"
            "        try: return original(source, *rest, **named)\n"
            "        finally: zw.COMMON = keep\n"
            "    return original(source, *rest, **named)\n"
            "b._compile_with_zig = tried\n")


exes = {}
for way in ways:
    name, _, flags = way.partition("=")
    exe = work / f"{name}.exe"
    code = build_line.replace("{exe}", str(exe))
    if name == "zig_clbridge":
        code = cl_bridge_code(pillar) + code
    elif flags:
        code = with_flags(flags.split()) + code
    run_python(code, "msvc" if name == "msvc" else "zig")
    exes[name] = exe

for setup in ("descriptions", "data_file"):   # (what the pillar's programs read, written beside them)
    if hasattr(module, setup):
        getattr(module, setup)(work)

best = {name: {} for name in exes}
printed = {}
for _ in range(runs):
    for name, exe in exes.items():
        done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=900, stdin=subprocess.DEVNULL)
        if done.returncode:
            sys.exit(f"{exe.name} stopped: {(done.stdout + done.stderr).decode(errors='replace')}")
        times, printed[name] = parse(done.stdout.decode("utf-8", "replace"))
        for kind, ms in times.items():
            best[name][kind] = min(best[name].get(kind, float("inf")), ms)

print(f"| {pillar}: way | kind | ms | Microsoft ms | Zig's difference | within 3% | facts |")
print("| --- | --- | ---: | ---: | ---: | --- | --- |")
for name in exes:
    if name == "msvc":
        continue
    if printed[name] == printed["msvc"]:
        facts = "identical"
    elif getattr(module, "same_work", lambda a, b: False)(printed[name], printed["msvc"]):
        facts = "same work"
    else:
        facts = "DIFFERENT"
    for kind, ms in best[name].items():
        print(f"| {name} | {kind} | {ms:.3f} | {best['msvc'][kind]:.3f} | {pct(ms, best['msvc'][kind])} | {facts} |")
for name, lines in printed.items():
    print(f"{name} facts: {lines}")

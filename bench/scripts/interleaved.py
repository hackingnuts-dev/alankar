"""Zig against Microsoft's tools, timed in turn. For each pillar's speed test, the Alankar program is built twice
(with Zig, and with ALANKAR_TOOLCHAIN=msvc), and the two are run one after the other, run by run, by the pillar's own
timer, so a slower core or a busy moment costs both alike. Prints one Markdown row per kind of work, and whether both
builds found the same.

    python bench/scripts/interleaved.py RUNS PILLAR [PILLAR ...]

Only for pillars whose speed test has time_kinds (not science or design: time those with two_ways.py; games, media
and ai with others_turns.py; the website with web_turns.py).
"""
import importlib
import os
import sys
from pathlib import Path

from common import pct, with_toolchain

os.environ.pop("ALANKAR_TOOLCHAIN", None)   # (Zig: the default)
runs = int(sys.argv[1])
print("| Pillar | Work | Zig | Microsoft | Zig's difference | Within 3% | Answers |")
print("| --- | --- | ---: | ---: | ---: | --- | --- |", flush=True)

for pillar in sys.argv[2:]:
    module = importlib.import_module(f"alankar.tools.bench_{pillar}")
    if not hasattr(module, "time_kinds"):
        print(f"| {pillar} | (no time_kinds: NOT RUN here) | | | | | |", flush=True)
        continue
    original_build, original_time = module.build_alankar, module.time_kinds
    built = {}   # Zig's program -> Microsoft's
    single = {}
    rows = []

    def build_both(source, exe, _build=original_build):
        _build(source, exe)
        twin = exe.with_name(exe.stem + "_msvc.exe")
        with_toolchain("msvc", lambda: _build(source, twin))
        built[Path(exe)] = twin

    def time_both(exes, runs_, work, *rest, _time=original_time):
        if isinstance(exes, dict):   # (a time_kinds that runs several programs in turn itself)
            more = dict(exes)
            for name, exe in exes.items():
                if Path(exe) in built:
                    more[name + "_msvc"] = built[Path(exe)]
            return _time(more, runs_, work, *rest)
        exe = Path(exes)
        if exe not in built:
            return _time(exe, runs_, work, *rest)
        best = {"zig": {}, "msvc": {}}
        facts = {}
        for _ in range(runs_):
            for chain, which in (("zig", exe), ("msvc", built[exe])):
                times, facts[chain] = _time(which, 1, work, *rest)
                for kind, value in times.items():
                    best[chain][kind] = min(best[chain].get(kind, float("inf")), value)
        single[exe.stem] = (best["msvc"], facts["msvc"])
        return best["zig"], facts["zig"]

    module.build_alankar, module.time_kinds = build_both, time_both
    found = module.run(runs, progress=lambda message: None)
    if isinstance(found, dict):
        found = dict(found)
        for stem, result in single.items():
            found[stem + "_msvc"] = result
    for name in list(found):
        program, device = (name, None) if isinstance(name, str) else name   # (speech's are (name, device))
        if not program.endswith("_msvc"):
            continue
        zig_times, zig_facts = found[program[:-5] if device is None else (program[:-5], device)]
        msvc_times, msvc_facts = found[name]
        checker = getattr(module, "same_work", None)
        same = ("identical" if zig_facts == msvc_facts
                else "same work" if checker and checker(zig_facts, msvc_facts) else "DIFFERENT")
        for kind in zig_times:
            rows.append((kind if device is None else f"{kind} ({device})", zig_times[kind], msvc_times[kind], same))
        rows.append(("one of each" if device is None else f"one of each ({device})", sum(zig_times.values()),
                     sum(msvc_times.values()), same))
    for kind, z, m, same in rows:
        print(f"| {pillar} | {kind} | {z:.3f} ms | {m:.3f} ms | {pct(z, m)} | {same} |", flush=True)

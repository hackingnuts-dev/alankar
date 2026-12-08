"""games, media and ai: the Alankar program built with Zig and with Microsoft's tools, timed in turn.

games and media: the pillar's own run, with its C++ build swapped for the Alankar program built by Microsoft's
tools. So "C++" in its results is the Microsoft build, and its screenshot check says whether both drew the same.
ai: both builds run in turn; the program's own training time.

    python bench/scripts/others_turns.py RUNS PILLAR [PILLAR ...]
"""
import importlib
import os
import shutil
import sys
from pathlib import Path

from common import pct, with_toolchain

os.environ.pop("ALANKAR_TOOLCHAIN", None)
runs = int(sys.argv[1])

from alankar.compiler import build, read_source  # noqa: E402
from alankar.tools.bench import speed_test_about  # noqa: E402

print("| Pillar | Work | Zig | Microsoft | Zig's difference | Within 3% | Answers |")
print("| --- | --- | ---: | ---: | ---: | --- | --- |", flush=True)
for pillar in sys.argv[2:]:
    if pillar in ("games", "media"):
        module = importlib.import_module(f"alankar.tools.bench_{pillar}")
        if pillar == "games":
            def as_msvc(exe, _m=module):
                with_toolchain("msvc", lambda: build(read_source(_m.GAME), exe, optimise=3, about=speed_test_about(),
                                                     path=_m.GAME))
            module.build_cpp = as_msvc
            zig, msvc, card, same = module.run(runs)
        else:
            def as_msvc(exe, _m=module):
                source = exe.parent / "video_player.alk"   # (beside the test video, as the pillar puts it)
                shutil.copy(_m.BENCH_DIR / "video_player.alk", source)
                with_toolchain("msvc", lambda: build(source.read_text(encoding="utf-8"), exe, optimise=3,
                                                     about=speed_test_about(), path=source, for_this_computer=True))
            module.build_cpp = as_msvc
            zig, msvc, same = module.run(runs)
        for kind in ("frame_mean_ms", "frame_p99_ms"):
            if kind in zig.runs[0]:
                z = min(r[kind] for r in zig.runs)
                m = min(r[kind] for r in msvc.runs)
                print(f"| {pillar} | {kind} (best of {runs}) | {z:.3f} ms | {m:.3f} ms | {pct(z, m)} | "
                      f"{'same picture' if same else 'DIFFERENT picture'} |", flush=True)
    elif pillar == "ai":
        from alankar.bridges.torch import libtorch
        from alankar.tools.bench import BENCH_DIR, bench_folder
        from alankar.tools.bench_ai import _run
        source = BENCH_DIR / "train_digits.alk"
        with bench_folder("ai") as work:
            work = Path(work)
            exes = {"zig": build(read_source(source), work / "train_digits.exe", optimise=3,
                                 about=speed_test_about(), path=source).exe}
            (work / "msvc").mkdir()
            exes["msvc"] = with_toolchain("msvc", lambda: build(read_source(source), work / "msvc" / "train_digits.exe",
                                                               optimise=3, about=speed_test_about(), path=source).exe)
            env = dict(os.environ)
            env["PATH"] = os.pathsep.join([str(libtorch() / "lib"), env.get("PATH", "")])
            best = {"zig": float("inf"), "msvc": float("inf")}
            accuracy = {}
            for _ in range(runs):
                for name, exe in exes.items():
                    training, whole, accuracy[name] = _run([str(exe)], env)
                    best[name] = min(best[name], training)
            print(f"| ai | training (best of {runs}) | {best['zig']:.3f} s | {best['msvc']:.3f} s | "
                  f"{pct(best['zig'], best['msvc'])} | accuracy {accuracy['zig']} / {accuracy['msvc']} |", flush=True)
    else:
        print(f"| {pillar} | (not one of games, media, ai: NOT RUN here) | | | | | |", flush=True)

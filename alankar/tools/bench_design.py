"""`alankar bench --design`: the design and 3D pillar's speed test. Three models made, measured and saved (STL and
STEP), written in Alankar (bench/design.alk) and in C++ (bench/design.cpp), which uses OpenCASCADE directly: the
same build of it (alankar install design), the same operations and the same meshing settings.

    the shelf bracket (examples/bracket), the wing section (examples/wing), a plate with 100 holes

The volumes both print must agree to a billionth: then they made the same models. C++ is built with cl /O2 only:
OpenCASCADE's C++ interface is built with Microsoft's compiler and its C++ library, which Zig's clang (libc++)
can't link with. The fastest of the runs counts.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine
from .bench_science import time_it

MODELS = ("the bracket", "the wing", "the plate with 100 holes")


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    """design.cpp against OpenCASCADE's headers and import libraries, its DLLs (and the C++ runtime) beside it."""
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.design import FLAGS, occt, runtime_folder
    from ..bridges.pe import needed
    from .install import design_pinned
    cl, env = msvc_environment()
    folder = occt()
    libraries = [f"{name}.lib" for name in (*design_pinned()["occt"]["link"], "TKDESTL")]
    flags = [f for f in FLAGS if f != "/W3"]
    done = subprocess.run([str(cl), "/nologo", *flags, f"/I{folder / 'inc'}", str(source), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}", "/link", f"/LIBPATH:{folder / 'lib'}", *libraries],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())
    import os
    import shutil
    folders = [folder / "bin"] + ([runtime] if (runtime := runtime_folder()) is not None else [])
    for library in needed(exe, folders):
        if library != exe and not (exe.parent / library.name).exists():
            try:
                os.link(library, exe.parent / library.name)
            except OSError:
                shutil.copy2(library, exe.parent / library.name)


def same_models(ours: str, theirs: str) -> bool:
    """The same three volumes, to a billionth."""
    a, b = ours.split(), theirs.split()
    return len(a) == len(b) == len(MODELS) and all(
        abs(float(x) - float(y)) <= 1e-9 * max(1.0, abs(float(y))) for x, y in zip(a, b))


def run(runs: int, progress=lambda message: None) -> dict:
    from ..bridges.design import occt
    occt()  # (with a message to install it, if it isn't)
    with bench_folder("design") as work:
        work = Path(work)
        progress("Building the C++ version (cl /O2, with OpenCASCADE)...")
        build_cpp(BENCH_DIR / "design.cpp", work / "design_cpp.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "design.alk", work / "design.exe")
        found = {}
        for name in ("design", "design_cpp"):
            progress(f"Running {name}.exe {runs} times...")
            found[name] = time_it(work / f"{name}.exe", runs, work)
        found["files"] = {p.name: p.stat().st_size for p in sorted(work.glob("*.st*"))}
    return found


def report(found: dict, runs: int) -> str:
    alankar, printed = found["design"]
    cpp, cpp_printed = found["design_cpp"]
    ratio = alankar / cpp
    lines = [f"Design speed test on {machine()}: the shelf bracket (examples/bracket) and the wing section "
             f"(examples/wing), each made, measured and saved as STL and STEP, and a 100 by 100 mm plate with 100 "
             f"holes made, measured and saved as STL; the fastest of {runs} runs each.", "",
             "| Program                                   | Time     | Alankar / it |",
             "| ---                                       | ---:     | ---:         |",
             f"| Alankar                                   | {alankar:6.3f} s |              |",
             f"| C++, cl /O2, OpenCASCADE 8.0.2 directly   | {cpp:6.3f} s | {ratio:12.2f} |", "",
             f"Alankar takes {ratio:.2f} times as long as C++ "
             + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                f"(the target is within {TARGET:.2f}: NOT met)."),
             "Both made the same models: their volumes agree to a billionth "
             f"({', '.join(f'{m} {v} cubic mm' for m, v in zip(MODELS, printed.split()))})."
             if same_models(printed, cpp_printed) else
             f"PROBLEM: the volumes differ: Alankar {printed.split()}, C++ {cpp_printed.split()}."]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Design speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8", newline="\n")
    same = same_models(found["design"][1], found["design_cpp"][1])
    return 0 if same and found["design"][0] / found["design_cpp"][0] <= TARGET else 1

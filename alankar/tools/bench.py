"""`alankar bench`: the speed test from the plan. The same programs, written in Alankar and in C++, are built
with full optimisation, run on this machine, and timed.

    alankar bench                    build and time every task (5 runs each; the fastest run counts)
    alankar bench --runs 10          more runs (steadier numbers)
    alankar bench --markdown FILE    also write the table as Markdown

The programs are in bench/: NAME.alk and NAME.cpp do the same work with the same steps, and must print exactly
the same answers (the table says so if they don't). The C++ is built twice: by Microsoft's compiler (cl /O2,
the static C runtime, like Alankar) and by clang++ -O3 -march=native (the clang that comes with Zig, from the
ziglang package; -march=native lets it use every instruction this processor has). Alankar is built by LLVM at
its highest level (3), for this computer too (--for-this-computer), so it is compared with clang like for like.
Each program is timed as a whole, from starting to finishing, as a person running it would see it.

On Linux there is no Microsoft compiler: the C++ is built by the same clang++ twice, statically with musl (as
Alankar's programs for Linux are: like for like) and with the system's glibc, linked as clang usually links (what
a C++ programmer on Linux gets).

The plan's target: Alankar within 10% of C++ on every task.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from ..errors import AlankarError, BuildError
from ..own_folder import OWN_FOLDER

BENCH_DIR = OWN_FOLDER / "bench"
TARGET = 1.10  # within 10% of C++
TASKS = [  # (file name, what it is), in the plan's order
    ("sort_numbers", "Sorting a million numbers"),
    ("multiply_matrices", "Multiplying matrices (500 x 500)"),
    ("find_primes", "Finding primes (below 2 million)"),
    ("simulate_planets", "Simulating planets (5 million steps)"),
    ("process_text", "Processing text"),
    ("read_write_files", "Reading and writing files"),
]


ON_LINUX = sys.platform.startswith("linux")
SUFFIX = "" if ON_LINUX else ".exe"
# The two C++ builds: (the table's heading, the summary's words). On Linux both are clang (see above).
FIRST = (("clang C++ (glibc)", "clang C++ with glibc (-O3 -march=native)") if ON_LINUX else
         ("MSVC C++", "Microsoft C++ (cl /O2)"))
SECOND = (("clang C++ (musl)", "clang C++ with musl, static like Alankar (-O3 -march=native)") if ON_LINUX else
          ("clang C++", "clang C++ (-O3 -march=native)"))


@dataclass
class Timing:
    task: str
    name: str
    cpp: float | None = None       # Microsoft C++ (on Linux: clang with glibc)
    alankar: float | None = None
    same_answers: bool = True
    problem: str = ""
    clang: float | None = None     # clang C++ (on Linux: static, with musl)

    @property
    def ratio(self) -> float | None:
        return self.alankar / self.cpp if self.cpp and self.alankar else None

    @property
    def clang_ratio(self) -> float | None:
        return self.alankar / self.clang if self.clang and self.alankar else None


def microsofts_objects(build):
    """For a C++ program built by Microsoft's compiler (cl /O2, the fixed baseline): Alankar's C it is linked with (a
    bridge's glue, raylib) is the copy Microsoft's compiler made too, whichever tools build the Alankar side, since
    Microsoft's linker can't read every object Zig's makes, and the baseline is then the same in every comparison."""
    from functools import wraps

    @wraps(build)
    def built_with_microsofts(*args, **kwargs):
        before = os.environ.get("ALANKAR_TOOLCHAIN")
        os.environ["ALANKAR_TOOLCHAIN"] = "msvc"
        try:
            return build(*args, **kwargs)
        finally:
            if before is None:
                os.environ.pop("ALANKAR_TOOLCHAIN", None)
            else:
                os.environ["ALANKAR_TOOLCHAIN"] = before
    return built_with_microsofts


def _msvc_environment():
    """cl.exe, and the INCLUDE and LIB folders it needs (found the same way the Alankar linker finds them)."""
    from ..backend.msvc_linker import msvc_environment
    return msvc_environment()


def build_cpp(source: Path, exe: Path) -> None:
    if ON_LINUX:  # (clang, linked with glibc as usual)
        done = subprocess.run([*clang(), *CLANG_FLAGS, "-o", str(exe), str(source)], capture_output=True, text=True,
                              cwd=exe.parent)
        if done.returncode != 0:
            raise BuildError(f"clang++ couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())
        return
    cl, env = _msvc_environment()
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", str(source), f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}"], capture_output=True, text=True, env=env,
                          cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


CLANG_FLAGS = ["-O3", "-march=native", "-std=c++17"]
STATIC_MUSL = ["-target", "x86_64-linux-musl", "-static"]  # (on Linux: as Alankar's programs are made)


def clang() -> list[str] | None:
    """clang++ (Zig's, from the ziglang package), or None if it isn't installed."""
    try:
        import ziglang  # noqa: F401
    except ImportError:
        return None
    return [sys.executable, "-m", "ziglang", "c++"]


def build_clang(source: Path, exe: Path, libraries: tuple[str, ...] = ()) -> None:
    done = subprocess.run([*clang(), *CLANG_FLAGS, *(STATIC_MUSL if ON_LINUX else []), "-o", str(exe), str(source),
                           *(f"-l{l}" for l in libraries)],
                          capture_output=True, text=True,
                          cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"clang++ couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def _build_dir() -> Path:
    """bench/build in Alankar's source (git-ignored); in a self-contained Alankar, whose folder may be read-only (a
    Linux one unpacked into /opt), bench-build in Alankar's home folder (~/.alankar)."""
    if (OWN_FOLDER / "pyproject.toml").is_file():
        return BENCH_DIR / "build"
    from ..bridges.build import alankar_home
    return alankar_home() / "bench-build"


BUILD_DIR = _build_dir()


@contextmanager
def bench_folder(name: str) -> Iterator[Path]:
    """Where a speed test builds and runs its programs: bench/build/<name>, inside the project (never the
    temporary folder), emptied first and kept afterwards, so the programs it timed can be looked at."""
    folder = BUILD_DIR / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    yield folder


def speed_test_about():
    """What the speed tests' Alankar programs say about themselves (see backend/version_info.py)."""
    from ..backend.version_info import About
    return About(company="Alankar", description="An Alankar speed test")


def build_alankar(source: Path, exe: Path) -> None:
    from ..compiler import build, read_source
    build(read_source(source), exe, optimise=3, path=source, for_this_computer=True, about=speed_test_about())


def time_program(exe: Path, runs: int, work: Path) -> tuple[float, str]:
    """The fastest of several runs, in seconds, and what the program printed."""
    best, printed = float("inf"), ""
    for _ in range(runs):
        started = time.perf_counter()
        done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=600)
        took = time.perf_counter() - started
        if done.returncode != 0:
            raise BuildError(f"{exe.name} stopped with code {done.returncode}: {done.stderr.decode(errors='replace')}")
        best = min(best, took)
        printed = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    return best, printed


def run(runs: int = 5, only: str | None = None, progress=print) -> list[Timing]:
    results = []
    with bench_folder("tasks") as work:
        for name, task in TASKS:
            if only and only not in name:
                continue
            timing = Timing(task, name)
            try:
                progress(f"{task}: building...")
                cpp, clang_exe, alankar = (work / f"{name}_{kind}{SUFFIX}" for kind in ("cpp", "clang", "alk"))
                build_cpp(BENCH_DIR / f"{name}.cpp", cpp)
                if clang():
                    build_clang(BENCH_DIR / f"{name}.cpp", clang_exe)
                build_alankar(BENCH_DIR / f"{name}.alk", alankar)
                progress(f"{task}: timing ({runs} runs each)...")
                timing.cpp, cpp_said = time_program(cpp, runs, work)
                if clang():
                    timing.clang, clang_said = time_program(clang_exe, runs, work)
                    if clang_said != cpp_said:
                        timing.problem = (f"{SECOND[0]}'s answers differ from {FIRST[0]}'s: {clang_said.split()} "
                                          f"and {cpp_said.split()}")
                timing.alankar, alankar_said = time_program(alankar, runs, work)
                timing.same_answers = cpp_said == alankar_said
                if not timing.same_answers:
                    timing.problem = f"different answers: C++ {cpp_said.split()} Alankar {alankar_said.split()}"
            except (AlankarError, BuildError, subprocess.TimeoutExpired) as problem:
                timing.problem = str(problem)
            results.append(timing)
    return results


def _seconds(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f} s"


def difference(timing: Timing, ratio: float | None = None) -> str:
    ratio = timing.ratio if ratio is None else ratio
    if ratio is None:
        return "-"
    if ratio >= 1:
        said = f"{ratio:.2f}x slower (+{(ratio - 1) * 100:.0f}%)"
    else:
        said = f"{1 / ratio:.2f}x faster ({(ratio - 1) * 100:.0f}%)"
    return said + (" *" if not timing.same_answers else "")


HEADER = ("Task", FIRST[0], SECOND[0], "Alankar", "Alankar vs " + FIRST[0].replace(" C++", ""),
          "Alankar vs " + SECOND[0].replace(" C++", ""))


def rows(results: list[Timing]) -> list[tuple]:
    return [(t.task, _seconds(t.cpp), _seconds(t.clang), _seconds(t.alankar), difference(t),
             difference(t, t.clang_ratio)) for t in results]


def _summary(results: list[Timing], ratio, against: str) -> str | None:
    timed = [ratio(t) for t in results if ratio(t) is not None]
    if not timed:
        return None
    geomean = 1.0
    for r in timed:
        geomean *= r
    geomean **= 1 / len(timed)
    within = sum(r <= TARGET for r in timed)
    return (f"Against {against}: within the plan's 10% target on {within} of {len(timed)} tasks; overall "
            f"(geometric mean) Alankar takes {geomean:.2f}x as long.")


def table(results: list[Timing]) -> str:
    lines = [HEADER] + rows(results)
    widths = [max(len(r[i]) for r in lines) for i in range(len(HEADER))]
    line = lambda r: "  ".join(c.ljust(w) if i in (0, 4, 5) else c.rjust(w)
                               for i, (c, w) in enumerate(zip(r, widths))).rstrip()
    out = [line(lines[0]), "  ".join("-" * w for w in widths)] + [line(r) for r in lines[1:]]
    said = [s for s in (_summary(results, lambda t: t.ratio, FIRST[1]),
                        _summary(results, lambda t: t.clang_ratio, SECOND[1])) if s]
    if said:
        out += [""] + said
    for t in results:
        if t.problem:
            out.append(f"* {t.task}: {t.problem}")
    return "\n".join(out)


def machine() -> str:
    cpu = platform.processor() or platform.machine()
    if ON_LINUX:
        try:
            names = [l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                     if l.startswith("model name")]
            cpu = names[0] if names else cpu
        except OSError:
            pass
        wsl = " (WSL 2)" if "microsoft" in platform.release().lower() else ""
        return f"{cpu}, Linux {platform.release()}{wsl}"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except OSError:
        pass
    return f"{cpu}, {platform.system()} {platform.release()}"


def compilers() -> str:
    if ON_LINUX:
        return (f"C++: clang++ {' '.join(CLANG_FLAGS)}, with glibc, and statically with musl. Alankar: LLVM, "
                "optimisation level 3, --for-this-computer, statically with musl.")
    return (f"C++: Microsoft cl /O2, and clang++ {' '.join(CLANG_FLAGS)}. Alankar: LLVM, optimisation level 3, "
            "--for-this-computer.")


def main(runs: int = 5, only: str | None = None, markdown: Path | None = None) -> int:
    results = run(runs, only, progress=lambda m: print(m, file=sys.stderr, flush=True))
    print(f"Speed test on {machine()}: the fastest of {runs} runs each.")
    print(compilers() + " Times include starting the program.")
    print()
    print(table(results))
    if markdown:
        lines = ["| " + " | ".join(HEADER) + " |", "| --- | ---: | ---: | ---: | --- | --- |"]
        lines += ["| " + " | ".join(r) + " |" for r in rows(results)]
        markdown.write_text(f"# Speed test: Alankar and C++\n\nOn {machine()}, the fastest of {runs} runs each. "
                            f"{compilers()}\n\n" + "\n".join(lines) + "\n\n"
                            + "\n".join(l for l in table(results).splitlines()[len(results) + 2:]) + "\n",
                            encoding="utf-8", newline="\n")
    return 1 if any(t.problem for t in results) else 0

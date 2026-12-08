"""A small C program built as Alankar's Zig builds link C (zig cc, Alankar's windows_runtime.c and Windows' own C
functions from ucrtbase.dll) and by Microsoft's cl /O2 /MT, then both run in its folder, one after the other.

    python bench/scripts/c_two_ways.py FILE.c [--data PILLAR] [--lib NAME ...]

--data PILLAR   first write the pillar speed test's data beside the programs (its data_file, e.g. signals' data.wav)
--lib NAME      a Windows library to link with too (winmm, ole32, ...)

    python bench/scripts/c_two_ways.py bench/scripts/crt_speed.c
    python bench/scripts/c_two_ways.py bench/scripts/ctype_probe.c
    python bench/scripts/c_two_ways.py bench/scripts/cos_speed.c
    python bench/scripts/c_two_ways.py bench/scripts/signals_parts.c --data signals --lib winmm --lib ole32
"""
import argparse
import importlib
import subprocess
from pathlib import Path

from common import out

from alankar.backend.msvc_linker import msvc_environment
from alankar.backend.zig_windows import COMMON, windows_c_functions, windows_runtime_object, zig

parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path)
parser.add_argument("--data")
parser.add_argument("--lib", action="append", default=[])
given = parser.parse_args()
source = given.source.resolve()
work = out(f"c-{source.stem}")
if given.data:
    importlib.import_module(f"alankar.tools.bench_{given.data}").data_file(work)
zig_exe, cl_exe = work / f"{source.stem}_zig.exe", work / f"{source.stem}_msvc.exe"
subprocess.run([*zig(), "cc", *COMMON, "-O2", "-D_CRT_SECURE_NO_WARNINGS", str(source),
                str(windows_runtime_object()), str(windows_c_functions()), *(f"-l{lib}" for lib in given.lib),
                "-o", str(zig_exe)], check=True, stdin=subprocess.DEVNULL, timeout=600)
cl, env = msvc_environment()
subprocess.run([str(cl), "/nologo", "/O2", "/MT", "/GS-", "/fp:precise", "/D_CRT_SECURE_NO_WARNINGS", str(source),
                *(f"{lib}.lib" for lib in given.lib), f"/Fe:{cl_exe}", f"/Fo:{work}\\"], check=True, env=env,
               cwd=work, stdin=subprocess.DEVNULL, timeout=600)
for exe in (zig_exe, cl_exe):
    print(f"--- {exe.name}", flush=True)
    subprocess.run([str(exe)], check=True, cwd=work, stdin=subprocess.DEVNULL, timeout=600)

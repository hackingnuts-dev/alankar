"""A small C program built as Alankar's Zig builds link C (zig cc, Alankar's windows_runtime.c and Windows' own C
functions from ucrtbase.dll) and by Microsoft's cl /O2 /MT, then both run, one after the other.

    python bench/scripts/c_two_ways.py bench/scripts/crt_speed.c
    python bench/scripts/c_two_ways.py bench/scripts/ctype_probe.c
"""
import subprocess
import sys
from pathlib import Path

from common import out

from alankar.backend.msvc_linker import msvc_environment
from alankar.backend.zig_windows import COMMON, windows_c_functions, windows_runtime_object, zig

source = Path(sys.argv[1]).resolve()
work = out(f"c-{source.stem}")
zig_exe, cl_exe = work / f"{source.stem}_zig.exe", work / f"{source.stem}_msvc.exe"
subprocess.run([*zig(), "cc", *COMMON, "-O2", str(source), str(windows_runtime_object()), str(windows_c_functions()),
                "-o", str(zig_exe)], check=True, stdin=subprocess.DEVNULL, timeout=600)
cl, env = msvc_environment()
subprocess.run([str(cl), "/nologo", "/O2", "/MT", str(source), f"/Fe:{cl_exe}", f"/Fo:{work}\\"], check=True,
               env=env, cwd=work, stdin=subprocess.DEVNULL, timeout=600)
for exe in (zig_exe, cl_exe):
    print(f"--- {exe.name}", flush=True)
    subprocess.run([str(exe)], check=True, stdin=subprocess.DEVNULL, timeout=600)

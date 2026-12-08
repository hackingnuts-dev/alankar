"""What running a program costs Windows, beyond its own work: page faults, and time in the kernel against time in the
program, for each program given, run in turn, the smallest of RUNS for each.

    python bench/scripts/process_costs.py RUNS FOLDER PROGRAM.exe [PROGRAM.exe ...]

(The programs run in FOLDER.) A program that gives memory back to Windows and takes it again pays for it in page
faults and kernel time, though its own code is no slower.
"""
import ctypes
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path


class Counters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def costs(exe: Path, folder: Path) -> tuple[int, float, float]:
    process = subprocess.Popen([str(exe)], cwd=folder, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    process.wait(timeout=900)
    handle = wintypes.HANDLE(process._handle)
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
    times = [wintypes.FILETIME() for _ in range(4)]
    ctypes.windll.kernel32.GetProcessTimes(handle, *map(ctypes.byref, times))
    in_ticks = [(t.dwHighDateTime << 32 | t.dwLowDateTime) / 1e4 for t in times]   # (milliseconds)
    return counters.PageFaultCount, in_ticks[2], in_ticks[3]


runs, folder = int(sys.argv[1]), Path(sys.argv[2])
best = {}
for _ in range(runs):
    for exe in sys.argv[3:]:
        found = costs(Path(exe), folder)
        best[exe] = tuple(map(min, zip(best.get(exe, found), found)))
for exe, (faults, kernel, user) in best.items():
    print(f"{Path(exe).name:24} page faults {faults:8,}  kernel {kernel:8.1f} ms  user {user:8.1f} ms")

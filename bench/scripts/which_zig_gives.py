"""Which of ucrtbase.dll's C functions does Zig build into a program itself, instead of calling Windows' copy?
A program that takes the address of every standard-named export is linked by Zig; dumpbin's list of what it imports
then shows the rest: the ones Zig gave from its own code (MinGW's or Zig's).

    python bench/scripts/which_zig_gives.py
"""
import re
import subprocess
import sys
from pathlib import Path

from common import out

from alankar.backend.msvc_linker import msvc_environment
from alankar.backend.zig_windows import TARGET, zig

work = out("which-zig-gives")
cl, env = msvc_environment()
dumpbin = Path(cl).with_name("dumpbin.exe")
exports = subprocess.run([str(dumpbin), "/nologo", "/exports", r"C:\Windows\System32\ucrtbase.dll"],
                         capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=300).stdout
names = sorted({m.group(1) for m in re.finditer(r"^\s+\d+\s+[0-9A-F]+\s+[0-9A-F]+\s+([A-Za-z]\w*)\s*$", exports,
                                                re.M)})
names = [n for n in names if not n.startswith("_")]
while True:
    source = "".join(f'extern char x_{n} __asm__("{n}");\n' for n in names)
    source += ("void *const every[] = {" + ",".join(f"&x_{n}" for n in names)
               + "};\nint main(void){return every[0]!=0;}\n")
    (work / "every.c").write_text(source, encoding="utf-8")
    done = subprocess.run([*zig(), "cc", "-target", TARGET, "-O0", "-w", str(work / "every.c"), "-o",
                           str(work / "every.exe")], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          timeout=600)
    if done.returncode == 0:
        break
    missing = set(re.findall(r"undefined symbol: (\w+)", done.stderr))
    if not missing:
        sys.exit(done.stderr[-3000:])
    names = [n for n in names if n not in missing]
imports = subprocess.run([str(dumpbin), "/nologo", "/imports", str(work / "every.exe")], capture_output=True,
                         text=True, env=env, stdin=subprocess.DEVNULL, timeout=300).stdout
imported = set(re.findall(r"^\s+[0-9A-F]+\s+(\w+)\s*$", imports, re.M))
own = [n for n in names if n not in imported]
print(len(names), "linked;", len(own), "given by Zig itself:")
print(" ".join(own))

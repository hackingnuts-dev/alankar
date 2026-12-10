#!/bin/bash
command -v objdump llvm-objdump gdb 2>&1; ls /usr/bin/*objdump* 2>/dev/null
dpkg -s binutils 2>/dev/null | grep -E "^(Status|Version)"
~/.venvs/alankar/bin/python -c "import capstone" 2>&1 | tail -1
ls ~/.venvs/alankar/lib/python3.14/site-packages | grep -i -E "llvm|capstone|zig" | head

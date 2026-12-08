"""What a program imports, by library, with the names from the C runtime's libraries listed.

    python bench/scripts/imports.py PROGRAM.exe
"""
import sys
from pathlib import Path

import common  # noqa: F401  (the repository on the path)
from alankar.understand.program import read_program

by = {}
for item in read_program(Path(sys.argv[1])).imports.values():
    by.setdefault(item.library.lower(), []).append(item.name)
for library, names in sorted(by.items()):
    print(library, len(names), " ".join(sorted(names)) if "crt" in library else "")

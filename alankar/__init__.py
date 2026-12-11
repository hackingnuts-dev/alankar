"""Alankar: a plain-English programming language.

A program travels through these stages, each in its own folder:

    reader/      text      -> tree of sentences   (uses patterns/ as data)
    checker/     tree      -> checked tree        (kinds of value, friendly errors)
    translator/  checked   -> internal instructions
    backend/     instructions -> LLVM -> object file -> Windows .exe
    runtime/     small helpers built into the program, only the ones it uses
"""

__version__ = "0.1.1"

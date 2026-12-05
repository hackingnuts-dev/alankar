# Alankar on Linux (x86-64)

```
alankar build for linux hello.alk     on Windows: makes hello, a program for Linux (cross-compiled)
alankar build hello.alk               on Linux: makes hello, a program for this computer
alankar run hello.alk                 on Linux: builds it and runs it here
```

A program built for Linux is one file: a static x86-64 ELF program with the C library (musl) inside it. It runs
on any x86-64 Linux with a kernel from 2012 or later (3.2), with nothing installed: no Alankar, no Python, no
libraries. The same program built on Windows (cross-compiling) and on Linux is the same file.

## How it is made

Alankar makes the same LLVM IR for Linux as for Windows, for the `x86_64-unknown-linux-musl` triple, and LLVM
turns it into machine code. Zig's C compiler (the pip package `ziglang`, which `build for web` and
`build for bare metal` already use) then links it, statically, with musl and with one file of Alankar's own:

`alankar/bridges/linux/windows_api.c`: the few Windows functions Alankar's runtime calls (writing to the console,
files and folders, threads, locks and waiting, the time, random numbers, the words after the program's name, a
sentence that goes too deep), written with the C library and Linux itself. So nearly every part of a program is
made the same way on both systems, and behaves the same. Where they differ, the Linux way is used:

| What | Windows | Linux |
|---|---|---|
| Text in names of files, folders and settings | UTF-16, turned into UTF-8 by Windows | UTF-8 (the same text) |
| Deleting a file | to the Recycle Bin | to the desktop's Trash (`~/.local/share/Trash`, the freedesktop.org Trash specification: a file manager can put it back) |
| Running a program (`run the program "..."`) | through `cmd.exe` | through `sh` |
| The stack for sentences that use themselves | 256 MB | 256 MB too (the program runs on a thread with that much; Linux gives the first thread 8 MB) |
| A program's exit code ended by a signal | | 128 plus the signal's number, as a shell says it |

`if building for linux:` is yes in a program built for Linux, and `if building for windows:` is no there, so steps
for one system can be left out of the other's program.

## What isn't on Linux yet

Each of these is refused while the program is built, by its line, saying what Linux has for it:

- the internet (getting web pages, asking the AI): Windows' WinINet; on Linux, libcurl with the system's
  certificates
- the pillars with bridges built for Windows: see [the Linux status report](linux-status.md)

## Testing on Linux

The tests run on Linux exactly as on Windows (see [the Linux status report](linux-status.md) for which are
Windows-only). On Windows, `tests/test_linux.py` also cross-compiles programs and runs them in WSL, if Ubuntu is
installed there.

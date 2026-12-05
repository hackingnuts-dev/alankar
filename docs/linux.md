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

- the pillars with bridges built for Windows: see [the Linux status report](linux-status.md)

The internet works on Linux through Alankar's own HTTPS client, on Mbed TLS built from its source by Zig (`alankar
install internet`: 5.6 MB to download, Apache-2.0, checked against its pinned SHA-256). It always checks servers'
certificates against the ones this computer trusts; its rules are in [the Linux status report](linux-status.md#the-https-client).

## Setting up Alankar's source on Linux

Windows and Linux install exactly the same Python packages: `requirements.lock` pins every one, with its
hashes. On Linux, [uv](https://docs.astral.sh/uv/) makes the environment without root (no `sudo`, no system
packages): it fetches a Python if the system's has no `venv`, and installs from the lock.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh      # uv, into ~/.local/bin (or download a release and check its SHA-256)
cd path/to/alankar
~/.local/bin/uv venv --python 3.14 ~/.venvs/alankar
~/.local/bin/uv pip sync --python ~/.venvs/alankar requirements.lock
~/.local/bin/uv pip install --python ~/.venvs/alankar --no-deps -e .
~/.venvs/alankar/bin/alankar doctor
```

Nothing else is needed to build and run programs for Linux: Zig (the `ziglang` package, in the lock) is the C
compiler and linker, and musl comes with it. `alankar doctor` says exactly what is missing, with the command that
fixes each: it checks the packages against the lock, builds and runs a small program for Linux, and lists the
pillars that are Windows only for now, with what Linux would use for each. Only QEMU (for `alankar run for bare
metal`) needs root (`sudo apt install qemu-system-x86 ovmf`); the doctor says so rather than running it.

On Windows, the venv comes from the same lock: `py -3.14 -m venv .venv`, then
`.venv\Scripts\python -m pip install --require-hashes -r requirements.lock` and
`.venv\Scripts\python -m pip install --no-deps -e .`.

## Testing on Linux

The tests run on Linux exactly as on Windows (see [the Linux status report](linux-status.md) for which are
Windows-only). On Windows, `tests/test_linux.py` also cross-compiles programs and runs them in WSL, if Ubuntu is
installed there.

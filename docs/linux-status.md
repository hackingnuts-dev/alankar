# Alankar on Linux: what works, what doesn't yet

Alankar builds programs for Linux (x86-64): from Linux itself (`alankar build`, `alankar run`), or from Windows
(`alankar build for linux`). How they are made is in [linux.md](linux.md). This page says how far it has got.

## What works

The whole core language, the same as on Windows:

- every parity concept that works on Windows works on Linux, except the one that uses the internet:
  `alankar parity` on Linux says 123 working, 85 different by design (as on Windows), 0 not built yet, and 1
  Windows only for now (16_09, network sockets and HTTP)
- every edge program shows exactly what it shows on Windows, with the same exit code, except where Linux differs
  by design (below)
- numbers and decimals are written the same way to the last digit (Alankar formats them itself, and works out
  the size of complex numbers itself, so neither C library's rounding shows)
- files and folders, reading what a person types, the words after the program's name, running other programs,
  the time, random numbers, steps at the same time (threads, locks, channels), a sentence that goes too deep
  (the same message; the stack is 256 MB, as on Windows)
- the test suite runs on Linux: the tests of the pillars below are skipped there, each saying why and what Linux
  would use
- `alankar doctor` on Linux says exactly what is missing, with the command that fixes each, and never uses
  `sudo` itself

### Speed

`alankar bench` on Linux compares Alankar with clang++ -O3 -march=native, built statically with musl (like for
like) and with glibc ([bench/RESULTS_LINUX.md](../bench/RESULTS_LINUX.md), in WSL 2 on the computer whose Windows
numbers are in [bench/RESULTS.md](../bench/RESULTS.md)):

| Task | clang C++ (glibc) | clang C++ (musl) | Alankar |
| --- | ---: | ---: | ---: |
| Sorting a million numbers | 0.026 s | 0.024 s | 0.023 s |
| Multiplying matrices (500 x 500) | 0.015 s | 0.019 s | 0.015 s |
| Finding primes (below 2 million) | 0.111 s | 0.111 s | 0.111 s |
| Simulating planets (5 million steps) | 0.152 s | 0.152 s | 0.162 s |
| Processing text | 0.028 s | 0.031 s | 0.031 s |
| Reading and writing files | 0.008 s | 0.007 s | 0.006 s |

Within the plan's 10% on all six tasks against clang with musl (overall, Alankar takes 0.92x as long), and on
five of six against clang with glibc (0.95x overall; processing text is 10% behind). What it took is in
[bench/README.md](../bench/README.md#on-linux).

### Different on Linux by design

- Deleting a file sends it to the desktop's Trash (`~/.local/share/Trash`, the freedesktop.org way), as it goes to
  the Recycle Bin on Windows.
- `run the program` goes through `sh` (on Windows, `cmd`). Commands such as `echo`, `exit 3` and `a && b` work in
  both; `cmd /c ...` is Windows only.
- Exit codes are 0 to 255 on Linux: a program that ends with a bigger or negative code ends with 255.
- The names of settings (environment variables) are case-sensitive: `PATH` and `Path` are different.

## Windows only, for now

These pillars' bridges are built for Windows only so far. A program for Linux that uses one is refused while it
is built, by its first line that does, naming what Linux would use; steps inside `if building for windows:` are
left out of a Linux build, so a program can have both. The table is generated from
[alankar/platforms.py](../alankar/platforms.py), the one place that says so (a test keeps this page in step).

| Pillar | On Windows | On Linux it would use |
| --- | --- | --- |
| Windows, buttons, text boxes and menus | Windows' own controls (user32, common controls) | GTK 4 |
| The internet (getting web pages, asking the AI) | WinINet | libcurl, with the system's certificates |
| Python functions inside a program | the Python bridge and python3.dll | the same bridge, built with Zig, embedding libpython3 |
| C functions from .obj and .lib files | Microsoft's object files (COFF) | .o and .a files built for Linux |
| Networks (training and using them) | LibTorch for Windows (CUDA) | LibTorch for Linux (CUDA or the processor) |
| Games, sounds and videos | raylib and FFmpeg, built for Windows | raylib for Linux (X11 or Wayland) and FFmpeg's Linux libraries |
| Websites and live connections | Winsock, WinHTTP and Windows' cryptography (BCrypt) | POSIX sockets (nearly the same code), and libsodium for hashes |
| Keeping remembered records (in a file, SQLite or PostgreSQL) | Windows' own SQLite (winsqlite3.dll) and PostgreSQL's libpq.dll | SQLite built in (its C, with Zig) and libpq.so |
| Shapes and 3D (design) | OpenCASCADE, built for Windows | OpenCASCADE built for Linux |
| Encryption, signatures and stored passwords | libsodium, built for Windows | libsodium built with Zig |
| Algebra, calculus and astronomy | Alankar's C and C++ bridge, built with Microsoft's compiler | the same C and C++, built with Zig |
| Readings of the computer and its settings | Windows' own functions (PDH, WMI, the registry) | /proc and /sys |
| Sounds: the microphone, WAV files, and naming what is heard | WASAPI and ONNX Runtime for Windows | PipeWire or ALSA, and ONNX Runtime for Linux |
| Notes, tunes, pitch and tempo | Alankar's C, built with Microsoft's compiler, and WASAPI | the same C built with Zig, and PipeWire or ALSA |
| Robots and the simulator | Alankar's robot core and simulator, built with Microsoft's compiler, and raylib | the same C built with Zig, and raylib for Linux |
| Heart signals and scans | Alankar's C, built with Microsoft's compiler, and raylib | the same C built with Zig, and raylib for Linux |
| Pictures, and finding faces, things and text in them | stb_image and ONNX Runtime for Windows | the same, with ONNX Runtime for Linux |
| Reading aloud, and hearing and translating speech | Windows' voices (SAPI), whisper.cpp and ONNX Runtime for Windows | speech-dispatcher or Piper for voices, and whisper.cpp and ONNX Runtime for Linux |
| Making, reading and printing PDFs | Windows' fonts and pictures (WIC), PDFium for Windows, and Windows' printing | fontconfig and FreeType, PDFium for Linux, and CUPS |
| Schedules, notifications, Task Scheduler and calendars | Task Scheduler, Windows' notifications and its ICU | systemd user timers (or cron), desktop notifications over D-Bus, and libicu |
| Planned file changes, and working other programs | UI Automation | AT-SPI (Linux desktops' accessibility bus) |
| Places, distances, routes and maps | Alankar's C, and Windows' drawing (GDI+) | the same C built with Zig, and cairo for drawing |
| Files and functions in the cloud (AWS) | WinHTTP and Windows' cryptography (CNG) | libcurl and libsodium |

Also Windows only, being about Windows programs themselves:

- `alankar outline` and the other tools that read built programs: they read Windows' PE files. Reading Linux's ELF
  files is to come.
- A program's name and version (`--version-info`): Windows keeps them in the program (Explorer shows them);
  Linux programs have no such place.
- `build for windows` from Linux: it links with Microsoft's linker, which is only on Windows.

## The plan

Each pillar comes over on its own, in this order (the easiest first, and the ones that need the most from
Linux's desktop last):

1. **Alankar's own C and C++, built with Zig** (algebra and astronomy, music, robots, healthcare, maps, and
   libsodium for security): the bridges are portable C, already built with Zig for the web and bare metal. They
   need building for `x86_64-linux-musl`, and their few Windows calls (drawing, sound) replaced.
2. **Websites, live connections and records**: Winsock becomes POSIX sockets (nearly the same calls), BCrypt's
   hashes become libsodium's, and SQLite is built in from its C.
3. **The internet and the cloud**: an HTTPS client (libcurl, or a small one over POSIX sockets with a TLS library
   built with Zig), using the system's certificates.
4. **Pillars that use Linux's own libraries** (GTK 4 windows, PipeWire or ALSA sound, CUPS printing, D-Bus
   notifications, AT-SPI for working other programs, ONNX Runtime and LibTorch): these libraries come with the
   system and use glibc, which a static musl program can't load. Programs that use them will be linked
   dynamically with glibc (Zig can target `x86_64-linux-gnu` too), and the rest stay static.
5. **Reading Linux programs**: `alankar outline` for ELF files.

Each step moves its pillar's row out of [alankar/platforms.py](../alankar/platforms.py), so the refusal, the
doctor, the skipped tests and this page all change together.

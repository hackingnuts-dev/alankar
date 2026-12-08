# Alankar on Linux: what works

Alankar builds programs for Linux (x86-64): from Linux itself (`alankar build`, `alankar run`), or from Windows
(`alankar build for linux`). How they are made is in [linux.md](linux.md). This page says how far it has got.

## What works

The whole core language, the same as on Windows:

- every parity concept that works on Windows works on Linux: `alankar parity` on Linux says 124 working, 85
  different by design (as on Windows) and 0 not built yet
- every edge program shows exactly what it shows on Windows, with the same exit code, except where Linux differs
  by design (below)
- numbers and decimals are written the same way to the last digit (Alankar formats them itself, and works out
  the size of complex numbers itself, so neither C library's rounding shows)
- files and folders, reading what a person types, the words after the program's name, running other programs,
  the time, random numbers, steps at the same time (threads, locks, channels), a sentence that goes too deep
  (the same message; the stack is 256 MB, as on Windows)
- the pillars whose bridges are Alankar's own C and C++ (step 1 of the plan, below), built by Zig into the
  program as on Windows: algebra, calculus and astronomy (with SGP4); notes, tunes, pitch and tempo; sounds (WAV
  files, made-up sounds, their frequencies and events); robots and the simulator; heart signals and CT scans; places,
  distances, routes, GPX and GeoJSON; and encryption, signatures, stored passwords and fingerprints, through
  libsodium built from its source release by Zig (`alankar install security`; MD5 and SHA-1, which Windows' own
  cryptography gives on Windows, are written from their standards and checked against their test vectors)
- websites and live connections (step 2): the same HTTP/1.1 server, on POSIX sockets and threads, serving pages,
  forms, files and templates, and live connections (WebSocket) from browsers, listening only on this computer
  (127.0.0.1 and ::1) unless told 'to the whole network'
- remembered records (step 2): in a file beside the program, or in SQLite (`ALANKAR_DATABASE=sqlite:PATH`), which
  is built into the program from SQLite's own C (`alankar install records`), and patients' records kept encrypted
- the internet and the cloud (step 3): getting pages, asking the AI, sending to pages, live connections the program
  opens (`ws://` and `wss://`), files and functions in the cloud (AWS), and the sample scan's first download, all
  through Alankar's own HTTP/1.1 client on Mbed TLS 3.6 (Apache-2.0), built into the program from Mbed TLS's
  source release by Zig (`alankar install internet`). See [The HTTPS client](#the-https-client), below
- every other pillar (step 4): see [Pillars that use Linux's own libraries](#pillars-that-use-linuxs-own-libraries),
  below
- reading built programs (step 5): `alankar outline`, `alankar functions` and `alankar instructions` read Linux
  programs as well as Windows ones (see the plan, below)
- the test suite runs on Linux: only the tests about Windows itself are skipped there, each saying why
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

### The HTTPS client

On Windows, programs reach the internet through Windows' own WinINet and WinHTTP. On Linux they use Alankar's own
client ([alankar/bridges/internet](../alankar/bridges/internet)), with these rules, which nothing in a program can
change:

- Every HTTPS server's certificate is checked, and its name against the address asked for, with the certificates
  this computer trusts (Ubuntu's `/etc/ssl/certs/ca-certificates.crt`; `sudo apt install ca-certificates` if it is
  missing). There is no way to turn the check off. `ALANKAR_CA_FILE` can name another file of trusted certificates
  instead (for a test server of one's own), and a program that uses it says so on its error output each time it
  starts, so it is never silent.
- TLS 1.2 or newer only (Mbed TLS 3.6 has nothing older in it at all).
- A redirect from https to http is never followed; the program is told why. A redirect to another computer is
  followed without the program's own headers (an AI key is never sent on).
- Every answer has limits: 30 seconds to connect, 60 seconds with nothing arriving (`ALANKAR_NET_QUIET_SECONDS` can
  make that shorter, never longer), 5 minutes for the whole answer, 64 KB of headers, 256 MB of answer, and 10
  redirects. A live connection waits for its next message as long as it takes, but a message that starts arriving
  must keep arriving.
- Anything refused is said in plain English: "localhost's identity couldn't be checked: its certificate has expired.
  Nothing was sent to it, as anyone could be pretending to be it."

[tests/test_https.py](../tests/test_https.py) checks each rule against servers on this computer, with certificates it
makes with `openssl`: an expired certificate, one for another name, a self-signed one, a redirect to http, a server
that only speaks TLS 1.1, an answer too big and one that stops coming. The reader of answers (headers and chunked
bodies) is fuzzed by itself ([tests/http_answer_fuzz.c](../tests/http_answer_fuzz.c)), with Zig's checks for
undefined behaviour on, and with each answer placed just before memory that can't be read.

Possible later additions: proxies (`HTTPS_PROXY`, and the system's proxy settings, which WinHTTP uses on Windows),
and HTTP/2 (HTTP/1.1 is enough for what programs ask for today, and is simpler to make safe).

### Different on Linux by design

- Deleting a file sends it to the desktop's Trash (`~/.local/share/Trash`, the freedesktop.org way), as it goes to
  the Recycle Bin on Windows.
- `run the program` goes through `sh` (on Windows, `cmd`). Commands such as `echo`, `exit 3` and `a && b` work in
  both; `cmd /c ...` is Windows only.
- Exit codes are 0 to 255 on Linux: a program that ends with a bigger or negative code ends with 255.
- The names of settings (environment variables) are case-sensitive: `PATH` and `Path` are different.

## Pillars that use Linux's own libraries

A program that uses one of Linux's own libraries (GTK 4, the sound server, CUPS, D-Bus, AT-SPI, ...), or a library
built for glibc (ONNX Runtime, LibTorch, OpenCASCADE, FFmpeg, PDFium), can't be one static musl file: it is made for
`x86_64-linux-gnu` at this computer's glibc version, linked dynamically, and finds the libraries Alankar puts beside
it (`$ORIGIN`), as a Windows program finds its DLLs. Such a program is built on Linux (or in WSL), where those
libraries are; from Windows it says so. Every other program is still one static file that runs on any x86-64 Linux,
and can still be built from Windows. The tools that build OpenCASCADE and whisper.cpp (CMake and Ninja) are pinned
in `alankar/toolchain/build_tools.toml`: where they aren't here, `alankar install design` and `install speech`
download them (31.4 MB, BSD-3-Clause and Apache-2.0; they say so and ask first) into `~/.alankar/build-tools`.
From Alankar's source, `requirements-linux-build.lock` installs the same files into the .venv.

`alankar doctor` in a release checks only what the release needs. Its own parts (Python, packages, files, Zig) are
fixed by unpacking the release again, never by pip or uv. Other people's tools (arduino-cli, wokwi-cli, QEMU,
VS Code) are listed when they are there, and never asked for. A missing library of Linux's own is named with its
Ubuntu package, as a program names it.

Building such a program needs none of those libraries, nor their development packages (`-dev`), nor `pkg-config`:

- A release has every bridge that is compiled against their headers prebuilt (made when the release is, on a
  computer that has the headers: `alankar/tools/release.py`, `prebuild_linux_bridges`), for glibc 2.28, so they serve
  any computer with that glibc or newer. raylib for Linux comes prebuilt too, and so does the bridge to LibTorch
  (with the tools built against it), for each LibTorch build, so `alankar install ai` needs no libstdc++ headers;
  it is built for glibc 2.32, as libstdc++'s headers ask (LibTorch itself asks for 2.28). Nothing prebuilt names the
  folders it was made in: making a release stops if one does. From Alankar's source, they are built
  on first use, and that needs the headers (`alankar doctor` names the `-dev` packages).
- A program isn't linked with Linux's libraries. Each of their functions it calls is a small trampoline
  ([lazy.py](../alankar/bridges/linux/lazy.py), [lazy_libraries.c](../alankar/bridges/linux/lazy_libraries.c)).
  The first call loads the library (`dlopen`), finds the function (`dlsym`), and from then on goes straight to it. So
  a program starts on any glibc Linux, and only needs a library when it first uses it: one that never prints never
  loads CUPS. ICU puts its version in its functions' names (`ucal_open_74`); the newest ICU there is is used.
- If a library isn't there (a minimal server, say), the program says what it was going to do, which library is
  missing, which Ubuntu package brings it, and the `sudo apt install` command. At a terminal it asks whether to
  install it now (sudo asks for the password), and carries on if that works; otherwise, or if the answer isn't yes,
  it installs nothing and stops. It never installs anything without asking.
- [system_libraries.toml](../alankar/bridges/linux/system_libraries.toml) lists the libraries, their packages and
  every function the bridges call in them. `python -m alankar.tools.linux_libraries` writes it from the prebuilt
  bridges, and making a release stops if it is out of date.
- `alankar doctor` on Linux says, in a release, whether each library is there (and the runtime package if not);
  `alankar outline` lists the libraries a program loads when first used.

- **Windows, buttons, text boxes, lists and menus**: GTK 4 ([gtk_ui.c](../alankar/bridges/linux/gtk_ui.c)). Each
  menu is a menu button with a popover. The tests drive the windows through AT-SPI, as screen readers do.
- **Pictures, and finding faces, things and text in them; naming what is heard**: stb_image (from raylib's
  source) and ONNX Runtime 1.32.0 for Linux (`libonnxruntime.so.1`, MIT), from the same pinned NuGet package as
  on Windows. A program that only works with pictures is still one static file. The answers are the same as on
  Windows: the same faces, things, confidences, pixels and bird-sound scores.
- **Games, sounds and videos, the robot simulator in 3D, heart signals and scans in a window**: raylib 6.2, built
  once by Zig for glibc with GLFW's X11 and Wayland backends. Windows are X11 ones wherever there is an X server
  (every Wayland desktop has XWayland, WSLg too); `ALANKAR_WAYLAND=1` chooses Wayland. Game text is in DejaVu Sans,
  where Windows uses Segoe UI. Video and sound in other formats use FFmpeg 8.1.4's **LGPL-only** build for Linux
  (pinned as `[ffmpeg_linux]` in toolchain/media.toml), never the system's FFmpeg. `alankar install media` checks
  that its configuration has no `--enable-gpl` or `--enable-nonfree`, and that each library says "LGPL version 3 or
  later".
- **Python functions**: the chosen Python's shared library (`libpython3.X.so.1.0`) is loaded when it is first needed.
  `ALANKAR_PYTHON` chooses the Python when building, and `ALANKAR_PYTHON_HOME` when running.
- **C functions from .o and .a files** built for Linux (x86-64 ELF). Each file is read first, so a file made for
  Windows, a missing function, or a call that is nowhere is explained by its line. A file that calls something only
  glibc has makes the program a glibc one, and a note says so.
- **Records in PostgreSQL**: a program that keeps records stays one static file. When `ALANKAR_DATABASE` names
  PostgreSQL, it starts `alankar-postgres`, a small helper `alankar build` puts beside it, which loads `libpq.so.5`.
- **Networks (training and using them)**: LibTorch 2.12.1 for Linux (BSD-3). On a computer with an NVIDIA graphics
  card (WSL included: Windows' driver gives it `libcuda.so.1`), `alankar install ai` gets the build for CUDA 13.2
  and the 15 NVIDIA libraries it needs, each pinned from PyPI by size and SHA-256 (2.47 GB to download, 3.7 GB
  unpacked), and networks run on the card: on an RTX 5090 Laptop GPU in WSL, a 4096 by 4096 matrix multiply takes
  4.3 ms. Without a card, or with `alankar install ai-for-processor`, it gets the build for the processor only
  (128 MB), and the program says networks run on the processor. A program that uses the card gets exactly the
  libraries it needs beside it, the ones LibTorch loads while it runs (cuDNN's parts, NVRTC's) included, hard-linked
  from the cache; the driver's own `libcuda.so.1` is never copied. LibTorch is built with GCC's libstdc++, so its
  bridge, `libalankar_torch.so`, is compiled against libstdc++'s headers (`libstdc++-15-dev`, GPL 3 with the GCC
  Runtime Library Exception, which leaves the programs under any licence).
- **Shapes and 3D (design)**: OpenCASCADE 8.0.2, built once from its pinned source by Zig, CMake and Ninja, into
  `~/.alankar/cache/occt-8.0.2-linux-gnu`, and rebuilt only when its version, settings, glibc or Zig change. A
  program that makes shapes gets `libalankar_design.so` and exactly the OCCT libraries it needs beside it.
- **Playing sounds, recording from the microphone, reading aloud, hearing and translating speech**: the sound
  server's library (libpulse, which PulseAudio, PipeWire and WSLg all answer); eSpeak NG for voices (English and
  Hindi), through speech-dispatcher when it has the language; and whisper.cpp and ONNX Runtime for Linux for
  hearing and translating.
- **Making, reading and printing PDFs**: fontconfig, FreeType and HarfBuzz for fonts and words (Hindi's joined
  letters too), embedded as subsets as on Windows; gdk-pixbuf for pictures; PDFium for Linux (chromium/8193,
  pinned as `[pdfium_linux]`) for reading; and CUPS for printing. "Print ... to the file" is written by PDFium
  itself, as there is no standard print-to-PDF printer on Linux. Which fonts there are differs between computers,
  so line breaks may differ too.
- **Maps in a window, or saved as pictures**: cairo draws the same 1200x800 picture, colours and layout. The window
  is GTK 4's, with the same dragging, zooming, R and Escape.
- **Readings of the computer and its settings**: /proc and /sys, with the same meanings and units. NVIDIA cards are
  read through NVIDIA's own library (libnvidia-ml.so.1, also in WSL), and temperatures and fans through hwmon. Each
  reading Linux isn't given says why. Linux has no power plans (a program asking for one says so); power modes are
  power-profiles-daemon's. Priorities are nice values. Linux lets an ordinary user lower a priority but not raise it
  again, so a change that couldn't be put back when the program ends isn't made, and the program says why.
- **Schedules, notifications and calendars**: schedules kept "even after a restart" become systemd user timers
  (`alankar-PROGRAM-N`), which `alankar schedules` lists and removes. Notifications go to the desktop's notification
  service over D-Bus. Calendars' time zones (Outlook's Windows names too) come from ICU.
- **Planned file changes, and working other programs**: planned changes are Alankar's own C, the same plan and undo
  file, and deleted files go to the Trash. Other programs are found, read, typed into, clicked and closed through
  AT-SPI; keys, and clicks on controls with no action of their own, through X11's XTest. Wayland lets no program
  do that in another program's window, so on a Wayland window the program says so.

### The libraries' licences

Nothing GPL is linked into an Alankar program; each library below is a separate file beside the program, with its
licence, and can be replaced.

| Library | Version | Licence | Where it comes from |
| --- | --- | --- | --- |
| FFmpeg (libavformat, libavcodec, libavutil, libswscale, libswresample) | 8.1.4 | LGPL 3 or later (the LGPL-only build: no `--enable-gpl`, no `--enable-nonfree`, checked on install) | FFmpeg-Builds, pinned by SHA-256 |
| OpenCASCADE | 8.0.2 | LGPL 2.1 with Open CASCADE's exception (LICENSE_LGPL_21.txt and OCCT_LGPL_EXCEPTION.txt beside every program that makes shapes) | built from its pinned source |
| PDFium | chromium/8193 | BSD-3 and Apache-2.0 | pdfium-binaries, pinned by SHA-256 |
| ONNX Runtime | 1.32.0 | MIT | Microsoft's NuGet package, pinned by SHA-256 |
| LibTorch (processor, or CUDA 13.2) | 2.12.1 | BSD-3, with its bundled libraries' own | download.pytorch.org, pinned by SHA-256 |
| NVIDIA's CUDA libraries (cuBLAS, cuFFT, cuSOLVER, cuSPARSE, cuRAND, NVRTC, nvJitLink, CUPTI, cuFile, NVSHMEM, the CUDA runtime) | CUDA 13.2 | NVIDIA's CUDA Toolkit EULA: shippable unmodified inside an application that does more than they do (its 2.3 and Attachment A); not open source | PyPI (NVIDIA's packages), pinned by SHA-256 |
| cuDNN, cuSPARSELt | 9.20, 0.8.1 | NVIDIA's own licences: their runtime libraries are shippable inside an application. cuDNN's rules out life-critical uses (medical, avionics, ...) without NVIDIA's agreement | PyPI, pinned by SHA-256 |
| NCCL, NVTX | 2.29.7, 13.2 | BSD-3, Apache-2.0 | PyPI, pinned by SHA-256 |
| raylib | 6.2 | zlib | built from its pinned source |
| libstdc++, libgcc_s | the system's | GPL 3 with the GCC Runtime Library Exception (which lets a program linked with them be under any licence) | the system's, used by LibTorch itself |

### What is still Windows only

No pillar. The tests and the refusal are driven by [alankar/platforms.py](../alankar/platforms.py), whose list is
now empty (a test keeps this page in step with it):

| Pillar | On Windows | On Linux it would use |
| --- | --- | --- |

And, being about Windows programs themselves:

- A program's name and version (`--version-info`): Windows keeps them in the program (Explorer shows them);
  Linux programs have no such place.
- `build for windows` from Linux: it links with Microsoft's linker, which is only on Windows.
- Windows' own settings: power plans, and Windows' priority classes beyond what nice values can say.

## The plan

Each pillar comes over on its own, in this order (the easiest first, and the ones that need the most from
Linux's desktop last):

1. **Alankar's own C and C++, built with Zig** (algebra and astronomy, music, robots, healthcare, maps, and
   libsodium for security): done. Their windows, pictures and sound devices are step 4.
2. **Websites, live connections and records**: done (PostgreSQL comes with step 4).
3. **The internet and the cloud**: done. Alankar's own HTTP/1.1 client on Mbed TLS, built with Zig, checking
   every server against the system's certificates; live connections the program opens, the cloud, and the sample
   scan's download use it too.
4. **Pillars that use Linux's own libraries**: done. These libraries come with the system and use glibc, which
   a static musl program can't load, so programs that use them are linked dynamically with glibc (Zig targets
   `x86_64-linux-gnu` too), and load those libraries when they first use them; the rest stay static. See above.
5. **Reading Linux programs**: done. `alankar outline`, `alankar functions` and `alankar instructions` read
   Linux programs (ELF) as well as Windows ones (PE), on either system: the file's sections, the libraries it is
   linked with, its functions (from its `.eh_frame` unwind table, Linux's `.pdata`), and a small table every
   Alankar program for Linux carries in a section of its own, `.alankar`
   ([outline_names.h](../alankar/bridges/linux/outline_names.h)): which Alankar made it, where its own steps
   start, and the names of the runtime's functions it calls (`WriteFile`, `fgets`, `alkgtk_window`, ...), since
   a Linux program has no imports or symbols to say so. The instructions are read by Capstone (BSD 3-clause; a
   Python package in requirements.lock), so nothing such as binutils is needed, and a Linux program is read on
   Windows as well. Its outline says the same things as the Windows one: what it asks and shows, the window and its parts,
   the files it uses, and the lines it keeps to say which one stopped it.

Each step moved its pillar's row out of [alankar/platforms.py](../alankar/platforms.py), so the refusal, the
doctor, the skipped tests and this page changed together.

# Alankar on Linux: what works, what doesn't yet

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
  cryptography gives on Windows, are written from their standards and checked against their test vectors). Only
  what needs a screen, a speaker or a microphone is still Windows only (the table below)
- websites and live connections (step 2): the same HTTP/1.1 server, on POSIX sockets and threads, serving pages,
  forms, files and templates, and live connections (WebSocket) from browsers, listening only on this computer
  (127.0.0.1 and ::1) unless told 'to the whole network'
- remembered records (step 2): in a file beside the program, or in SQLite (`ALANKAR_DATABASE=sqlite:PATH`), which
  is built into the program from SQLite's own C (`alankar install records`), and patients' records kept encrypted
- the internet and the cloud (step 3): getting pages, asking the AI, sending to pages, live connections the program
  opens (`ws://` and `wss://`), files and functions in the cloud (AWS), and the sample scan's first download, all
  through Alankar's own HTTP/1.1 client on Mbed TLS 3.6 (Apache-2.0), built into the program from Mbed TLS's
  source release by Zig (`alankar install internet`). See [The HTTPS client](#the-https-client), below
- the test suite runs on Linux: the tests of what is still Windows only are skipped there, each saying why and what
  Linux would use (a test stopped by a part of a pillar that is Windows only is skipped the same way)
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

## Windows only, for now

These pillars, and these parts of pillars, are built for Windows only so far. A program for Linux that uses one is
refused while it is built, by its first line that does, naming what Linux would use; steps inside `if building for windows:` are
left out of a Linux build, so a program can have both. The table is generated from
[alankar/platforms.py](../alankar/platforms.py), the one place that says so (a test keeps this page in step).

| Pillar | On Windows | On Linux it would use |
| --- | --- | --- |
| Windows, buttons, text boxes and menus | Windows' own controls (user32, common controls) | GTK 4 |
| Python functions inside a program | the Python bridge and python3.dll | the same bridge, built with Zig, embedding libpython3 |
| C functions from .obj and .lib files | Microsoft's object files (COFF) | .o and .a files built for Linux |
| Networks (training and using them) | LibTorch for Windows (CUDA) | LibTorch for Linux (CUDA or the processor) |
| Games, sounds and videos | raylib and FFmpeg, built for Windows | raylib for Linux (X11 or Wayland) and FFmpeg's Linux libraries |
| Shapes and 3D (design) | OpenCASCADE, built for Windows | OpenCASCADE built for Linux |
| Readings of the computer and its settings | Windows' own functions (PDH, WMI, the registry) | /proc and /sys |
| Recording from the microphone | waveIn and WASAPI | PipeWire or ALSA |
| Naming what is heard (the bird-sound model) | ONNX Runtime for Windows | ONNX Runtime for Linux |
| Playing sounds | WASAPI (the speech pillar's) | PipeWire or ALSA |
| The robot simulator shown in 3D | raylib, built for Windows | raylib for Linux |
| Heart signals and scans shown in a window, or saved as pictures | raylib, built for Windows | raylib for Linux |
| Pictures, and finding faces, things and text in them | stb_image and ONNX Runtime for Windows | the same, with ONNX Runtime for Linux |
| Reading aloud, and hearing and translating speech | Windows' voices (SAPI), whisper.cpp and ONNX Runtime for Windows | speech-dispatcher or Piper for voices, and whisper.cpp and ONNX Runtime for Linux |
| Making, reading and printing PDFs | Windows' fonts and pictures (WIC), PDFium for Windows, and Windows' printing | fontconfig and FreeType, PDFium for Linux, and CUPS |
| Schedules, notifications, Task Scheduler and calendars | Task Scheduler, Windows' notifications and its ICU | systemd user timers (or cron), desktop notifications over D-Bus, and libicu |
| Planned file changes, and working other programs | UI Automation | AT-SPI (Linux desktops' accessibility bus) |
| Maps shown in a window, or saved as pictures | Windows' drawing (GDI and WIC) | cairo |

Also Windows only for now, chosen when a program runs rather than when it is built (so it says so when it runs):

- Records kept in PostgreSQL (`ALANKAR_DATABASE=postgresql://...`): on Windows through libpq.dll; on Linux it will
  use libpq.so, with the glibc-linked programs of step 4. A program built for Linux keeps them in a file or SQLite.

Also Windows only, being about Windows programs themselves:

- A program's name and version (`--version-info`): Windows keeps them in the program (Explorer shows them);
  Linux programs have no such place.
- `build for windows` from Linux: it links with Microsoft's linker, which is only on Windows.

## The plan

Each pillar comes over on its own, in this order (the easiest first, and the ones that need the most from
Linux's desktop last):

1. **Alankar's own C and C++, built with Zig** (algebra and astronomy, music, robots, healthcare, maps, and
   libsodium for security): done. Their windows, pictures and sound devices are step 4.
2. **Websites, live connections and records**: done (PostgreSQL comes with step 4).
3. **The internet and the cloud**: done. Alankar's own HTTP/1.1 client on Mbed TLS, built with Zig, checking
   every server against the system's certificates; live connections the program opens, the cloud, and the sample
   scan's download use it too.
4. **Pillars that use Linux's own libraries** (GTK 4 windows, PipeWire or ALSA sound, CUPS printing, D-Bus
   notifications, AT-SPI for working other programs, ONNX Runtime and LibTorch): these libraries come with the
   system and use glibc, which a static musl program can't load. Programs that use them will be linked
   dynamically with glibc (Zig can target `x86_64-linux-gnu` too), and the rest stay static.
5. **Reading Linux programs**: done. `alankar outline`, `alankar functions` and `alankar instructions` read
   Linux programs (ELF) as well as Windows ones (PE), on either system: the file's sections, the libraries it is
   linked with, its functions (from its `.eh_frame` unwind table, Linux's `.pdata`), and a small table every
   Alankar program for Linux carries in a section of its own, `.alankar`
   ([outline_names.h](../alankar/bridges/linux/outline_names.h)): which Alankar made it, where its own steps
   start, and the names of the runtime's functions it calls (`WriteFile`, `fgets`, `alkgtk_window`, ...), since
   a Linux program has no imports or symbols to say so. The instructions come from GNU objdump (binutils, which
   Linux has); on Windows, reading a Linux program's header works, and its instructions are read in Linux (or
   WSL). Its outline says the same things as the Windows one: what it asks and shows, the window and its parts,
   the files it uses, and the lines it keeps to say which one stopped it.

Each step moves its pillar's row out of [alankar/platforms.py](../alankar/platforms.py), so the refusal, the
doctor, the skipped tests and this page all change together.

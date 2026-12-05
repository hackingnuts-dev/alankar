# The speed test

The plan's benchmark: the same six programs written in Alankar (`NAME.alk`) and in C++ (`NAME.cpp`), built with
full optimisation and timed on the same machine. The target is Alankar within 10% of C++ on every task.

    alankar bench                       build both versions of every task, run each 5 times, print the table
    alankar bench --runs 10 --task primes
    alankar bench --markdown bench/RESULTS.md

Each pair does the same work with the same steps (and, for decimals, the same arithmetic in the same order),
and `alankar bench` checks that all three print exactly the same answers. C++ is built twice: with Microsoft's
`cl /O2` and the static C runtime, and with `clang++ -O3 -march=native` (the clang 22 that comes with Zig, from
the ziglang package, with libc++). Alankar is built with LLVM at level 3 and `--for-this-computer`, so it is compared
with clang like for like (Zig's clang builds for this processor too). Times are whole runs, start to finish; the fastest of
the runs counts. The latest numbers are in [RESULTS.md](RESULTS.md).

`simulate_planets.alk` is the classic n-body test, with a list of planets: the pairs change each other's
velocities with `change item i of planets's vx to ...`, and `for each planet in planets:` moves each one.

## What the results say

- **Finding primes, processing text:** within 3% of C++ from the start.
- **Simulating planets:** +5%. Each planet is a record of its own, and after each change to a planet's speed
  LLVM reads where the planet is again, since it can't tell the two apart; C++ keeps the planets side by side.
- **Sorting a million numbers:** at first +32%: Alankar sorted with the C library's `qsort`, which calls a
  comparing function through a pointer for every comparison. Now each kind of list gets its own merge sort with
  the comparison built in (and the next item chosen without a branch), so it is faster than `std::sort`; equal
  items now keep their order.
- **Multiplying matrices:** at first +18%: every `item k of row` was a call that checked the position. Now
  checks that can't fail are left out (see alankar/translator/checks.py) and the list's memory is read
  directly, so LLVM turns the inner loop into vector instructions. Both versions now multiply row by row
  (`answers[j] += r * b[k][j]`), the order whose inner loop can be vectorised at all; each answer is still added
  up in the same order, so the results are the same as row by column.
- **Reading and writing files:** at first about 370 times slower, because `add ... to the end of the file` opened
  the file, added one line and closed it again, a hundred thousand times (C++ written that way took as long).
  Now the file is kept open behind the scenes with a 64 KB buffer, and flushed and closed whenever anything
  else could look at it: Alankar is now faster than the C++ version.

## Against clang

All six tasks are now within 10% of clang (see RESULTS.md). How it got there:

clang is the stronger opponent: against it Alankar is behind on every task (1.40x as long overall), while it is
ahead of Microsoft's compiler (0.79x). (Zig's clang builds for this very processor even without
`-march=native`, so leaving that flag out changes nothing.) What is known so far:

- **Finding primes:** at first +58%: clang's default tuning ("tune-cpu"="generic") divides with a 32-bit
  instruction whenever both numbers fit in 32 bits; Alankar set LLVM up with no tuning. Now every function is
  marked as clang marks it by default (target-cpu x86-64, tune-cpu generic): level with clang.
- **Sorting:** at first +62% (Alankar's merge sort against libc++'s `std::sort`). Lists of numbers, text, dates
  and choices now use pattern-defeating quicksort (alankar/backend/pdqsort.py), with a branch-free partition:
  level with clang. Records sorted by a field keep the stable merge sort.
- **Processing text, reading and writing files:** at first +53% and +31%, mostly memory: every piece of text
  was its own Microsoft `malloc` (clang's `std::string` keeps short words inside itself), and numbers became
  text with `sprintf`. Now the runtime has its own memory (handed out in order from 1 MB blocks, one set for
  each thread; see runtime/output.py), its own buffered output written with `WriteFile`, its own number to
  text, and writes and reads files with Windows itself (runtime/files.py). Text is now within 10% of clang,
  and files ahead of it.
- **Simulating planets:** at first +12%. Records made one after another now sit side by side (Alankar's own
  memory hands it out in order), and loads and stores are tagged with LLVM's type-based alias information
  (`alias_tag` in llvm_backend.py): a list's fields, its items, and each field of each kind of record never
  overlap, so changing a planet's speed no longer makes LLVM read again where the planets are. Now +10%, on the
  edge of the target: clang knows there are exactly 5 planets (`COUNT` in the C++) and unrolls the pair loops
  completely, while Alankar's run to the list's length, known only when the program runs.
- **Multiplying matrices:** at first +33%. Built for the same processor, Alankar's inner loop was already
  clang's (clang for plain x86-64: 0.026 s, Alankar 0.027 s); the benchmark's clang uses this processor's AVX2
  and fused multiply-add. So: `alankar build --for-this-computer` (what the benchmark now uses), decimal
  `plus`, `minus` and `times` may be fused into one multiply-add as C and C++ allow, list lengths and changed
  items are tagged for LLVM, adding to a list is written inline (only growing it is a call), and, the biggest
  step, memory pieces of 64 bytes or more (and lists growing past that) start on 32-byte boundaries, so 32-byte
  vector loads never straddle two cache lines. Now level with clang.

## On Linux

`alankar bench` on Linux has no Microsoft compiler to compare with, so it builds the C++ with the same clang twice:
statically with musl, as Alankar's programs for Linux are (like for like), and with glibc, as clang usually links
(what a C++ programmer on Linux gets). The latest numbers, in WSL 2's Ubuntu on the same computer, are in
[RESULTS_LINUX.md](RESULTS_LINUX.md): all six tasks within 10% of clang with musl (overall Alankar takes 0.92x as
long), and five of six against glibc (0.95x; processing text is 10% behind).

The first run found three things that only Linux had:

- **Reading and writing files** took 8.1 s, a thousand times clang's. Zig 0.17's C library (which replaced
  musl's string functions with its own) measures the whole text before `strstr` or `strcspn` look in it, so
  splitting 100,000 lines read the rest of the text for every line. `windows_api.c` now has its own, which stop
  where the answer is: 0.006 s, ahead of clang.
- **Processing text** was 27% behind: page faults, not text. Alankar never gives memory back while a program
  runs, and Linux makes new memory's pages one at a time. Its 1 MB blocks now come from `mmap` with
  `MAP_POPULATE`, all of a block's pages at once: level with clang with musl.
- `strlen` from `windows_api.c` instead of Zig's (which goes a byte at a time) made processing text 10%
  *slower*: LLVM knows what `strlen` does and works out the length of fixed text itself. So the runtime keeps
  calling `strlen`.

## The AI pillar

    alankar bench --ai                  train the handwritten-digit reader on the graphics card, 5 runs each

`train_digits.alk` trains the network through Alankar's LibTorch bridge; `train_digits.cpp` trains the same
network the same way in C++ with LibTorch directly (same layers, made in the same order, Adam at 0.001, 64
digits at a time in a new random order each round, seed 1). Both must reach exactly the same accuracy. The
target is the same: Alankar's training within 10% of C++. The latest numbers are in [RESULTS_AI.md](RESULTS_AI.md).

## The games pillar

    alankar bench --games               Coin Run against the same game in C++ with raylib, 5 runs each

`examples/coin_run/coin_run.alk` is the milestone game: a platformer with 13 coins, a score, animated sprites,
moving clouds, music and sound effects. `coin_run.cpp` is the same game in C++, calling raylib directly and
linked with the same raylib library: the same sprites, physics, drawing, text (Segoe UI), music and sounds.
Both read the same `ALANKAR_GAME_*` settings, so they are run the same way. They get the same keys at the same
frames (run right and left in turns, jumping every 50 frames), and each frame stands for 1/60 of a second, so
both play exactly the same game. Their last frames must be the same picture, pixel for pixel.

Frames are measured uncapped (3,000 of them), start to finish: the game's steps, raylib sending the drawing to
the graphics card, and showing it. The target is the same as the others: Alankar's frames within 10% of C++.
"Work" is the game's own steps alone. raylib only collects what is drawn until the frame ends, so the work is
a few microseconds either way. Then each plays 10 seconds at 60 frames a second, as a person would play it.
The latest numbers are in [RESULTS_GAMES.md](RESULTS_GAMES.md).

What they say:

- **Frames:** level with C++ (0.99x), at about 2,900 frames a second uncapped. Nearly all of a frame's time is
  raylib and the graphics card, and both call the same raylib the same number of times.
- **Work, 99th percentile:** about 1 frame in 100 has 0.13 ms of Alankar's own work, against 0.01 ms in C++.
  The likely cause, not yet confirmed, is the score text, which is joined anew each frame in Alankar's own
  memory, so now and then a frame starts a new block. It is under 1% of a 60-a-second frame, and doesn't show
  in the frame times.
- **At 60 a second:** 99% of frames are within 16.8 ms for both. Each also has one slow frame (70 to 100 ms)
  in the 10 seconds, in C++ as well as Alankar.

## The web pillar

    alankar bench --web                 the booking website against the same website in C++, 3 runs each

`examples/booking/booking.alk` is the milestone web app. `booking.cpp` is the same website in C++. As in the main
speed test, it is built twice: with `cl /O2` (as Alankar's web bridge is), and with Zig's `clang++ -O3
-march=native` (linked with `-lws2_32`; skipped if the ziglang package isn't there). Both are built the same way. It listens on 127.0.0.1. Each connection gets a
thread of its own, which reads requests with the connection kept open and answers requests for the folder's
files itself. Every other request goes to one program thread, which answers them one at a time. The bookings are
kept in the same file, in the same format, and read again for each question. Before anything is timed, the two
get the same requests (bookings made, refused and cancelled) and must answer byte for byte the same. Then each
gets the same 200 bookings. `load.c` asks one address again and again over 32 connections at once for 5
seconds, and counts the answers. The C++ is ordinary C++: a `std::string` for each field, with `+=`. The latest
numbers are in [RESULTS_WEB.md](RESULTS_WEB.md).

What they say:

- **Against clang:** clang's build answers a little fewer requests than Microsoft's (about 0.93x on the
  addresses that read bookings). The time goes to the C++ library's strings, files and memory, and Zig's clang
  uses libc++ and MinGW's C library rather than Microsoft's. So Alankar is 1.27x to 1.44x clang there, and level
  on files.
- **Files from the folder (`/`):** level (1.00x). Both use the same sockets and threads, and Windows does the work.
- **Addresses that read the bookings:** at first Alankar answered 0.20x to 0.69x as many requests as C++.
  Three things made the difference, and now it answers 1.17x to 1.37x as many:
  - `lines is lines joined with a joined with b ...` copied all of `lines` once for every `joined with`. Now
    the pieces are worked out first and joined from the right, so the long text is copied once.
  - In a loop that changes the text only that way, nothing else in the loop reads it, and no taught sentence is
    used, the text is now built in a text builder that keeps spare room (`alk_build_...`). The name still has
    the whole text after every step. Lists written as text or JSON are built this way too, rather than joined
    item by item, which took time n squared.
  - The file store read each text field a character at a time into a buffer of its own. Now text without
    escapes goes straight into one block reused for every read.

## The media pillar

    alankar bench --media               a video player, against the same player in C++ with FFmpeg, 5 runs each

`video_player.alk` plays a video in a 1280 by 720 window, as big as fits, with its sound, until it ends.
`video_player.cpp` is the same player written the ordinary way in C++. It calls FFmpeg (the same pinned DLLs)
and raylib (the same library) directly. It decodes pictures as they fall due, converts only the one shown to RGBA,
sends it to the graphics card and draws it, and feeds the sound to a raylib audio stream, as the media bridge
does. Both read the same `ALANKAR_GAME_*` settings, so they are run the same way.

The video is made for the test by the pinned FFmpeg's own `ffmpeg.exe`: 10 seconds of its test picture, 1920 by
1080, 30 pictures a second, H.264 at 8 Mbit/s (OpenH264), with AAC sound. Uncapped, each frame stands for 1/30 of
a second, so every frame decodes, converts and shows the next picture: 300 frames. Their last frames must be the
same picture, pixel for pixel. Then each plays the whole video at 60 frames a second, as it would be watched. The
latest numbers are in [RESULTS_MEDIA.md](RESULTS_MEDIA.md).

What they say: level with C++ (1.01x). Between 660 and 770 full HD pictures a second (from run to run) are
decoded, converted and drawn, nearly all of it in FFmpeg and the graphics card, and both call them the same way. At 60 frames a second, 99% of frames
are within 16.7 ms for both. Each has one slow frame (about 70 ms) at the start, while the sound card starts.

## The science pillar

    alankar bench --science             a week of satellite passes, against C++ calling the same SGP4, 5 runs each

`passes.alk` reads `visual.tle` (the elements of the 155 satellites in Celestrak's "visual" group, the brightest,
fetched on 2 December 2026 and kept here so the work never changes), makes each one a satellite, and prints every
pass over Greenwich above 10 degrees in the week from 2 December 2026, 20:00 UTC: 5,452 passes. `passes.cpp` does
the same in C++, calling the pillar's astronomy code (`astronomy.cpp`, with David Vallado's `SGP4.cpp`) directly,
so the comparison is of everything Alankar puts around it: reading and splitting the file, making the satellites,
the calls, and building and printing the lines. Alankar's output must be exactly C++'s (cl); clang's maths library
rounds a little differently, so one time of the 5,452 lands on the other side of a half second, and its answers
must agree to within a second. The latest numbers are in [RESULTS_SCIENCE.md](RESULTS_SCIENCE.md).

What they say: level with C++ (1.00x with cl, 0.96x against clang). Nearly all the time is SGP4: about 1.6 million
positions, looking every minute (or more often for faster orbits), then each rise, highest point and set found to a
millisecond.

How right the answers are is tested in `tests/test_science.py`, against published data: all 588 positions and
velocities in Vallado's verification file (`tcppver.out`) within a centimetre, and the ISS's passes over Greenwich
and Sydney for a week as Skyfield (an independent library) predicts them, every time within a second.

## The design and 3D pillar

    alankar bench --design              a bracket, a wing and a drilled plate, against C++ with OpenCASCADE, 5 runs each

`design.alk` makes three models, measures each and saves it:
- the shelf bracket (`examples/bracket`), saved as STL and STEP;
- the NACA 2412 wing section (`examples/wing`), saved as STL and STEP;
- a 100 by 100 mm plate with 100 holes, made as one cut, saved as STL.

`design.cpp` makes the same three in C++ with OpenCASCADE directly. It uses the same build of OCCT (`alankar install
design`), the same operations and the same meshing (0.01 mm, 0.2 radians), and is written as a C++ programmer would
use OCCT: its own STL writer (binary, as Alankar writes) and its STEP writer, with no checks of its own. The volumes
both print must agree to a billionth, so they made the same models. C++ is built with cl /O2 only: OCCT's C++
interface is built with Microsoft's compiler and C++ library, and Zig's clang (with libc++) can't link with it.
The latest numbers are in [RESULTS_DESIGN.md](RESULTS_DESIGN.md).

What they say: level with C++ (1.02x). Timed one model at a time (5 runs, fastest):

| Model    | Alankar | C++     | Alankar / C++ |
| ---      | ---:    | ---:    | ---:          |
| bracket  | 0.126 s | 0.076 s | 1.65          |
| wing     | 4.870 s | 4.823 s | 1.01          |
| plate    | 0.308 s | 0.268 s | 1.15          |

- **The wing** is nine tenths of the time: meshing its curved surface to 0.01 mm (189,000 triangles) and writing
  it. Both spend that time in OCCT.
- **The bracket's extra 50 ms, and the plate's 40 ms,** are the checks Alankar's bridge makes and the C++ doesn't.
  Each cut measures the volume before and after, so a cut that misses says so instead of doing nothing. Each hole
  first finds where its line meets the shape. Each rounding checks it left a valid solid.

The first version of the C++ wrote text STL, OCCT's default, which made it slower than Alankar (0.81x). It now
writes binary, as Alankar does.

How right the shapes are is tested in `tests/test_design.py`:
- volumes against their formulas (the bracket's, worked out by hand, to 10 digits);
- the wing's outline against the NACA formula, point by point;
- the saved files read back by Python itself, closed and facing outward.


## The system and device pillar

    alankar bench --system              what each reading of the computer costs, against C++, 5 runs each

`system.alk` takes each kind of reading 200 times and times each kind separately:
- the processor;
- memory;
- drives;
- the battery;
- the network;
- the graphics card;
- the running programs;
- temperatures.

`system.cpp` takes the same readings in C++, written as a C++ programmer would: structs, vectors and strings. It
calls the same Windows functions (performance counters, device queries, the process list) and NVIDIA's management
library. Both then print what doesn't change from one moment to the next: threads, memory, and the number of drives,
graphics cards and temperatures. These must agree, so both read the same computer. C++ is built with cl /O2. The
latest numbers are in [RESULTS_SYSTEM.md](RESULTS_SYSTEM.md).

What they say: level with C++ (0.98x for one of every reading on battery, 0.99x plugged in). Almost all the time is
spent waiting for the hardware:
- **Temperatures, about 22 ms.** Nearly all of it is the SSD answering a temperature question (an NVMe health-log
  query). The battery takes 4 ms to say it has no temperature sensor, so both versions ask it once and remember.
  The thermal-zone counters are opened once, not on every reading.
- **The battery, about 4.7 ms.** This is the battery driver's status query.
- **Running programs, about 3.5 ms.** This is Windows' list of about 400 processes, and the two versions are
  within 5% of each other.
- **Every other reading takes well under a tenth of a millisecond.** The memory reading is about 0.3 microseconds
  in both, so its 1.15x is a tenth of a microsecond.

The first reading of each kind waits a quarter of a second, so that rates such as usage, disk speed and network
speed have something to measure. That wait isn't timed in either version.


## The security and encryption pillar

    alankar bench --security            what secret work costs, against C++ with libsodium, 5 runs each

`security.alk` times each kind of secret work separately, on a 16 MB file the speed test writes first (the same
bytes every time):
- a SHA-256 fingerprint of the file;
- encrypting it with a password, and decrypting it back (Argon2id, then XChaCha20-Poly1305 in 64 KB chunks);
- signing it, and checking the signature (Ed25519);
- protecting a password for storing (Argon2id);
- a new key pair;
- a random key of 32 bytes.

`security.cpp` does the same work in C++ with the same library, libsodium, written as a C++ programmer would:
strings, vectors and RAII for files. It writes the same encrypted layout as Alankar, so the two do the same work.
Both then print the file's SHA-256, the decrypted copy's SHA-256, whether the signature checks out and whether the
password matches. These must agree, and the copy must be the file exactly. C++ is built with cl /O2 against the same
libsodium. The latest numbers are in [RESULTS_SECURITY.md](RESULTS_SECURITY.md).

What they say: level with C++ (1.00x for one of each kind). Nearly all the time is in libsodium itself:
- **Encrypting and decrypting 16 MB, about 61 ms each.** About 36 ms of it is Argon2id making the key from the
  password (deliberately slow, so guessing passwords is slow too); the rest is the stream at roughly 650 MB/s,
  including writing the file.
- **Protecting a password, about 37 ms.** This is Argon2id with the same limits.
- **SHA-256 of 16 MB, about 39 ms; signing and checking, about 27 ms each.** Signing hashes with SHA-512, which is
  faster than SHA-256 on this processor.
- **A new key pair, about 37 microseconds; a random key, about 0.1 microseconds.** A random key used to take 5.6
  microseconds, 53 times as long as C++: the bridge kept the key's bytes in libsodium's guarded memory, which costs
  two page allocations each time. The key is handed back as ordinary text anyway, so it now uses a stack buffer
  that is wiped afterwards, and is level with C++.

## The signals pillar

    alankar bench --signals             what work with sounds costs, against C++ with the same model, 5 runs each

`signals.alk` times each kind of work with sounds separately. It works on a minute of sound the speed test writes
first (the same every time): quiet noise, with made-up two-note calls, rising sweeps and short tones in it. The
kinds are:
- reading the minute from a WAV file;
- making a minute's tone;
- its strongest frequency (FFT pieces of 8,192 samples, half overlapping, averaged);
- its events;
- saving it as a WAV file;
- naming what is heard in its first half minute, with BirdNET+ V3.0 (powered by BirdNET) through ONNX Runtime.

`signals.cpp` does the same work in C++, written as a C++ programmer would: `std::vector`, `std::complex`, the ONNX
Runtime C++ API. It uses the same methods, and the same model through the same ONNX Runtime. Both then print what
they found: the strongest frequency, how many events, when the first starts, how many sounds were named and the
first. These must agree. C++ is built with cl /O2. The latest numbers are in [RESULTS_SIGNALS.md](RESULTS_SIGNALS.md).

What they say: level with C++ (1.03x for one of each kind).
- **Naming 30 seconds of sound, about 95 ms.** This is the model itself, in ONNX Runtime, for both.
- **The strongest frequency of a minute, about 52 ms (1.10x).** This is the FFT, written the same way in both.
- **Reading and saving a minute's WAV, about 4 to 5 ms.** Saving was 1.33x and reading 1.12x until the bridge did
  each in one go, as the C++ does, with a direct path for the usual 16-bit, one-channel files. Reading is now
  faster than the C++, which reads the file through a stream.

## The robotics pillar

    alankar bench --robotics            what a robot program's work costs in the simulator, against C++ on the
                                        same robot core, 5 runs each

`robotics.alk` drives the rover in the world "robot course" (`robot_course.toml`, beside it: the oval track, with a
red ball ahead and to the right) and times each kind of work separately:
- finding the red ball in the camera's picture (160 by 120, ray-cast by the simulator, then a search for the
  colour's biggest patch);
- following the line for 10 simulated seconds (1,000 ticks of the core, 10,000 steps of the simulator's physics);
- driving a square of half-metre sides, smoothly, keeping straight with the wheels and gyroscope, while watching
  for something closer than 5 centimetres every tick.

`robotics.cpp` does the same work in C++, calling the same robot core and simulator (`robotics_bridge.c`, built
with the same flags) directly, as a C++ programmer using the core as a library would. So the test measures what
Alankar adds on top: its sentences, the loops it writes for steps that take time, the watcher's checks and the
bridge calls. Both then print where the work left the robot: which way the ball was, where the line following
ended and where the squares ended. These must agree to 1e-9 (the simulator is seeded, so they do exactly). The two
programs run in turn, one after the other: run as five of one and then five of the other, the second was up to 15%
faster on this laptop, whichever it was (the processor warming up, or the process landing on a slower core). The
latest numbers are in [RESULTS_ROBOTICS.md](RESULTS_ROBOTICS.md).

What they say: level with C++ (1.01x for one of each kind). Nearly all the time is the core and the simulator,
which are the same C in both: a picture from the camera is about 3.7 ms, and 10 simulated seconds of following the
line about 2.5 ms (about 4,000 times faster than real time). Alankar's own part is one bridge call a tick.


## The healthcare pillar

    alankar bench --healthcare          what reading a heart signal, making one up, finding its beats and reading
                                        a CT series cost, against C++ with the same methods, 5 runs each

An educational tool, not a medical device. `healthcare.alk` works on record 119 of the MIT-BIH Arrhythmia Database
(half an hour, two leads at 360 samples a second, from `examples/heart/mitdb`, ODC-By 1.0; its notice and licence are
copied beside the test) and times each kind of work separately:
- reading the record: its header, the 1.95 MB of samples in format 212 (the first lead kept) and the beats marked
  in its `.atr` file;
- making up half an hour of heart signal at 72 beats a minute, with an early beat every 6 (bell-curve P, Q, R, S and
  T waves, noise and a wandering baseline);
- finding the beats in a fresh copy of the record (a copy, because a signal's beats are found once and kept): the
  zero-phase band-pass, the slope squared and averaged over 150 milliseconds, the adaptive thresholds and the search
  back after a long gap, each beat's width, and which look irregular (early, after a long pause, an unusual shape
  against the median beat, wide);
- reading a CT series of 120 DICOM slices, 256 by 256, that the harness writes itself (explicit VR little endian,
  2.5 millimetres apart, an intercept of minus 1024, files named out of order): every file's header, the slices
  put in order by position, and every pixel rescaled. (Never the downloaded sample.)

`healthcare.cpp` does the same work in C++ with the same methods (std::vector, iostreams for the header), as a C++
programmer would write it. Both then print what they found: how many beats and how many look irregular, the heart
rate, the first irregular beat's time and why, how many beats are marked, how many beats of the made up signal
look irregular, and the series' slices, depth and two of its values. These must agree exactly. The two programs run in turn, as the robotics test's do. The latest
numbers are in [RESULTS_HEALTHCARE.md](RESULTS_HEALTHCARE.md).

What they say: level with C++ (0.97x for one of each kind). Finding the beats in half an hour takes about 24 ms in
both (about 75,000 times faster than real time). Alankar reads the record a little faster, as its bridge reads the
header with C's own functions where the C++ uses iostreams.

## The images and vision pillar

    alankar bench --vision              what reading, editing and saving pictures and finding faces, things and text
                                        cost, against C++ with the same libraries and models, 5 runs each

It needs `alankar install games` (stb_image comes with raylib) and `alankar install vision` (the models).
`vision.alk` works on three pictures from `examples/photos`: two public-domain photos and a sign drawn for the tests.
It times each kind of work separately:
- reading a 960 by 881 JPEG (`crew.jpg`) and checking its Exif orientation;
- making an edited copy: scaled to half (stb_image_resize2, in sRGB), turned 30 degrees (bilinear, onto a larger
  see-through canvas), in sepia, blurred by 3 (three box blurs each way) and sharpened (an unsharp mask);
- saving that copy as a JPEG (quality 90);
- finding the faces in `crew.jpg` (YuNet), the things in `astronaut_and_dogs.jpg` (YOLOX-S) and the text in
  `sign.png` (PP-OCRv3's detector, then the CRNN reader on each word).

Each model runs once before the timing starts, so loading it isn't counted. `vision.cpp` does the same work in C++
with the same methods, the same stb_image files and the same ONNX Runtime and models, as a C++ programmer would
write it: std::vector for pixels and ONNX Runtime's C++ API. Both then print what they found: the photo's and the
copy's sizes, how many faces and where the first is, how many things and the surest one's name, place and
confidence, and the sign's words. These must agree exactly, and the copy each saves as a BMP must be the same
bytes. The two programs run in turn. The latest numbers are in [RESULTS_VISION.md](RESULTS_VISION.md).

What they say: level with C++ (1.03x for one of each kind). The models take most of the time: about 27 ms to find
the things and 23 ms to read the sign, on the processor. The first version of the bridge gave each model its own
pool of threads, and with four models those pools fought over the cores: finding the things took 172 ms. This test
found that. Now all four share one pool, in the bridge and in the C++ alike.

## The speech and language pillar

    alankar bench --speech              hearing, translating, reading aloud and finding commands, against C++
                                        on the same whisper.cpp, Opus-MT and Windows voices, 3 runs each

`speech.alk` hears the 11 seconds of `jfk.wav` (from whisper.cpp's own samples, taken from the cached source),
translates sentences English to Hindi and Hindi to English, reads a sentence aloud into memory, and finds a command
in heard text 1,000 times. `speech.cpp` does the same in C++, calling whisper.cpp, ONNX Runtime and SAPI directly,
with the same quiet-recording gate, the same Silero VAD and the same command matching. Each runs with the graphics
card (Vulkan) and again with `ALANKAR_SPEECH_DEVICE=processor`, and both must hear, translate and match the same.
The latest numbers are in [RESULTS_SPEECH.md](RESULTS_SPEECH.md).

What they say: level with C++ (1.04x for one of each kind). The RTX 5090 hears 13 times as fast as the processor;
Silero VAD, which keeps noise and silence from being heard as words, about doubled the time on the card (about
0.37 s for 11 seconds of speech), still about 30 times faster than real time.

## The documents and print pillar

    alankar bench --documents           making and saving PDFs and reading their text, against C++ calling the
                                        same C functions and the same PDFium, 3 runs each

`documents.alk` makes and saves a seven-page report 20 times (a heading, English and Hindi text, a picture, a bar
chart and a table of 200 rows), makes and saves three sheets of 21 address labels 20 times, and reads the report's
text back 20 times. The PDF writer is Alankar's own C, so `documents.cpp` calls the very same C functions with the
same values (numbers turned into text the same way) and reads with PDFium in the same way; both must make PDFs with
the same pages and the same text, character for character. Nothing is printed. The latest numbers are in
[RESULTS_DOCUMENTS.md](RESULTS_DOCUMENTS.md).

What they say: level with C++ (1.00x for one of each kind). The work is in the C: laying out the pages, shaping the
Hindi, cutting the fonts down to the letters used and compressing, about 8 ms for the seven-page report. What the
language adds (turning 200 records into rows of text, the calls) doesn't show.

## The time and scheduling pillar

    alankar bench --scheduling          making, saving, reading and working out calendars, and finding days of
                                        months, against C++ calling the same C functions, 3 runs each

`scheduling.alk` makes 500 appointments 20 times (one in ten repeats every week on Monday and Wednesday ten times,
one in ten every month on the third Monday) and saves them as an .ics calendar. It reads the calendar back as
written 20 times, works out every appointment in 2027 with repeats included 20 times, and finds the third Monday
and the last Friday of 2,400 months 20 times. Calendars are read and written by Alankar's own C, so
`scheduling.cpp` calls the very same C functions with the same values. Both must find the same 500 appointments,
the same 1,197 in the year, and the same sum of days. Nothing is put in Task Scheduler. The latest numbers are in
[RESULTS_SCHEDULING.md](RESULTS_SCHEDULING.md).

What they say: level with C++ (1.00x for one of each kind). Making the calendar is mostly writing the file. Reading
it and working out repeats is the C's own parsing and date arithmetic. Finding days of months is 4,800 small calls,
where what the language adds around a call would show, and it doesn't.

## The automation pillar

    alankar bench --automation          planning, carrying out and undoing moves of 1,000 files, and reading and
                                        filling in a window's boxes, against C++ calling the same C functions

`automation.alk` makes 1,000 files of four types. It plans moving them into folders by type, shows the plan and
is answered no, 5 times. Then it plans the same, carries it out (yes) and undoes it (yes), 5 times. It reads a box
in the tests' own small window (`tests/automation_form.c`) 200 times and fills in two of its boxes 100 times. The
work is done by Alankar's own C with Windows' UI Automation, so `automation.cpp` calls the very same C functions
with the same values, shows the same plans and reads the same typed answers. Both must end with all 1,000 files
back where they were, and must read and fill in the same boxes. Each program runs in a folder of its own inside
`bench/build/automation`, and opens and closes only the test window. The latest numbers are in
[RESULTS_AUTOMATION.md](RESULTS_AUTOMATION.md).

What they say: level with C++ (0.98x for one of each kind). Planning is checking each move against the files
there and the moves before it. Tidying is mostly Windows moving 2,000 files and making folders. Reading and filling
in is UI Automation finding the box in the window, which takes about 20 ms a box whoever asks.

## The sound and music pillar

    alankar bench --music               making notes and tunes, and hearing pitch, notes and tempo, against C++
                                        calling the same C functions

`music.alk` makes 200 quarter-second piano notes 5 times. It makes a 64-note flute tune and fades it out 5 times,
finds the pitch of a 2-second note 10 times, hears the tune's notes 5 times, and finds the tempo of a 9.6-second
rhythm 10 times. Music is made and heard by Alankar's own C, so `music.cpp` calls the very same C functions with
the same values. Both must make 50 seconds of notes, hear A4 at the same hertz, hear all 64 notes of the tune, and
find 100 beats a minute. Nothing is played and the microphone isn't used. The latest numbers are in
[RESULTS_MUSIC.md](RESULTS_MUSIC.md).

What they say: level with C++ (1.00x for one of each kind). Making notes is adding up sine waves for every sample.
Hearing pitch is YIN's comparison of the sound with itself at every delay, the costliest step. Tempo is a short
search over an onset curve, where what the language adds around a call would show, and it doesn't.

## The maps and location pillar

    alankar bench --maps                towns found by name, distances, routes by road, GPX files and pictures of
                                        maps, against C++ calling the same C functions

`maps.alk` finds 10 towns by name 20 times, works out the distance between every two of 10 cities 1,000 times
(100,000 distances, by Vincenty's formula on WGS-84), finds five routes by road (Delhi to Mumbai, Paris to Berlin,
Madrid to Warsaw, Rome to Vienna, Chicago to Houston) 3 times, saves the route from Paris to Berlin as GPX and reads
it back 20 times, and draws a map of it as a 1200 by 800 PNG 3 times. Places, routes and maps are Alankar's own C,
so `maps.cpp` calls the very same C functions with the same values and the same map data. Both must find the same
latitudes, distances and route lengths, and read back the same 438 points. It needs `alankar install maps`; nothing
is sent over the network. The latest numbers are in [RESULTS_MAPS.md](RESULTS_MAPS.md).

What they say: level with C++ (1.00x for one of each kind). Drawing the map (land, lakes, borders, the route, twice
as big and then made smaller and smooth) is the costliest step; a route is an A* search over about 65,000 road
points. Finding a town is a search of 7,342 names, and a distance is a few iterations of Vincenty's formula: there,
what the language adds around a call would show, and it doesn't.

## The cloud pillar

    alankar bench --cloud               files put in the cloud, listed and fetched, cloud functions run, and
                                        everything made listed, against C++ calling the same C functions

`cloud.alk` puts a 2,239-byte file in the cloud 20 times (asking first each time, answered yes), lists the cloud
files 20 times, fetches the file 20 times, runs a cloud function (`bench_count.alk`, an Alankar program counting
words) on it 5 times, lists everything made 10 times, and then cleans up. Files and functions in the cloud are
Alankar's own C, so `cloud.cpp` calls the very same C functions with the same values, and works out and shows the
same questions. Both run against a fake AWS on this computer (`alankar/bridges/cloud/fake.py`), which checks every
request's signature as AWS does. Nothing is made in anyone's AWS account, and the internet's ups and downs don't
count. Both must list, fetch and count the same, and leave the fake AWS empty. The latest numbers are in
[RESULTS_CLOUD.md](RESULTS_CLOUD.md).

What they say: level with C++ (1.01x for one of each kind). Each request is signed (Signature Version 4: five
HMACs and two SHA-256s) and sent over HTTP, and putting a file there also asks first. Running a cloud function is
by far the costliest: the fake starts Node.js for each run, as Lambda starts a runtime. In the cloud itself, the
network's round trips (tens of milliseconds) would dwarf all of it.

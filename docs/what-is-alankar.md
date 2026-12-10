# What is Alankar?

**Alankar is a programming language you write in plain English sentences,** one sentence a line:
`show "Hello"`, `add 1 to total`, `for each score in scores:`. It turns them into a real program for Windows or
Linux, built as machine code by LLVM, which runs with nothing else installed.

```alankar
scores is a list of 72, 91, 85
show "Average: " joined with the average of scores
```

## What it is for

The same kind of sentences reach from a first "hello" to:
- windows and buttons;
- websites, and the internet;
- AI, with neural networks on the graphics card;
- games, sound, video and documents;
- 3D designs for printing;
- robots and boards.

Each of these areas is a **pillar**. The five demos in [examples/demos](../examples/demos) show five of them,
each in under 50 lines, and `alankar demos` builds and runs them all.

A mistake is explained in plain English: which line, what is wrong, and how to fix it.

## What is measured

- **Speed:** on six standard tasks (sorting, matrices, primes, planets, text, files), Alankar takes 1.00 times as
  long as clang C++ (`-O3 -march=native`), and 0.56 times as long as Microsoft C++ (`cl /O2`), overall. That is
  the geometric mean of the fastest of 5 runs each, on an Intel Core Ultra 9 275HX with Windows 11, measured on
  2 December 2026 ([bench/RESULTS.md](../bench/RESULTS.md)).
  - Every task is within 10% of clang, or faster.
  - On Linux it takes 0.92 times as long as clang C++ (built with musl) ([bench/RESULTS_LINUX.md](../bench/RESULTS_LINUX.md)).
  - `alankar bench` runs the same tests on your computer.
  - The speed demo times one task on yours.
- **Tests:** Alankar's own tests run on Windows and on Linux before each change is merged. Each release's notes
  give the counts, with the date and commit of the run.

## Installing it

One download: an installer for Windows 10 and 11, or a package for 64-bit Linux. Nothing else is needed: no
Python, no compiler, no administrator rights. Bigger parts, such as LibTorch for AI, are downloaded only when a
program needs them. Alankar says each one's size and licence, and asks first.

The installer and the package are signed with the project's key. Alankar checks that signature itself when it
upgrades (`alankar upgrade`).

## What it isn't, yet

- It runs on 64-bit Windows and Linux on x86-64. It doesn't run on macOS, or on ARM computers.
- Boards (Arduino, ESP32, Raspberry Pi Pico) only use part of the language: numbers, text, maths, decisions,
  loops, taught sentences, waiting, and the pins.
- It is young. Version 0.1 is its first public release. The known limits are listed on their own page, and
  [the roadmap](plan-roadmap-2027.md) says what comes next.

## Licence

Alankar is open source, under the Apache License 2.0. What it carries from others, and their licences, is listed
in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

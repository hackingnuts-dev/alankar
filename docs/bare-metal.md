# Bare metal: Alankar OS

Alankar can build a program with no operating system under it. The computer's firmware starts it directly, and
nothing else runs. This is the first step of the operating systems pillar: Alankar OS.

```
alankar build for bare metal hello.alk      makes hello.efi: a UEFI program for x86-64 computers
alankar run for bare metal hello.alk        builds it, then opens it in a virtual machine (QEMU), in a window
```

```
show "Hello from Alankar OS"
```

When the program ends, Alankar OS says so, waits for a key, and switches the computer off. A problem that stops the
program is shown in red, then it does the same.

The milestones are in [examples/alankar_os](../examples/alankar_os): `hello.alk` boots and says hello, and
`keyboard.alk` reads the keyboard and shows what is typed, `memory.alk` shows the memory manager at work,
`turns.alk` runs two programs taking turns, and `shell.alk` is a tiny command shell (help, time, date, memory,
echo, reboot and off).

## Restarting and switching off

```
restart the computer                  restarts it straight away
switch the computer off               switches it off straight away
```

Anything still to be shown is shown first, and Alankar OS says what it is doing. These two are for bare metal only.
Built for Windows, a board or the web they are refused, saying why: a program there shares the computer with others,
and only the person using it decides when it restarts. So no Alankar program can restart or switch off this
computer.

In `alankar run for bare metal`, a restart starts the program again, as a real computer would. In the tests, QEMU
reports a restart (`guest-reset`) instead of carrying it out, so they can check it was asked for.

## The keyboard

```
key is the next key pressed           waits for a key, and gives it as text
show key without a new line           shows it, and stays on the line
rub out the last letter shown         takes back the letter before the cursor, as Backspace does
ask for name                          shows each letter as it is typed; Backspace takes one back; Enter ends it
```

`the next key pressed` is the letter typed (`"a"`, `"A"`, `"7"`, `"é"`), or the key's name for a key that types no
letter: `"enter"`, `"backspace"`, `"tab"`, `"escape"`, `"up"`, `"down"`, `"left"`, `"right"`, `"home"`, `"end"`,
`"page up"`, `"page down"`, `"insert"`, `"delete"`, `"f1"` to `"f12"`. The space bar gives `" "`. Nothing is
shown until the program shows it. On bare metal, keys come from the firmware's keyboard driver (UEFI's simple text
input), which reads the PC's keyboard.

The same sentences work on Windows. In a console each key is read as it is pressed. When what is typed comes from
a file or another program instead, the key is the next letter there, and the end of a line is `"enter"`. A board
has no keyboard, so `the next key pressed` is refused there.

## Where it runs: only in a virtual machine

`alankar run for bare metal` only ever starts the program inside QEMU, a virtual machine, with OVMF as its UEFI
firmware. It never runs on this computer's own hardware.

- **No real disks.** The virtual machine's only disk is a read-only view of a temporary folder that holds the program
  (`EFI/BOOT/BOOTX64.EFI`, where UEFI firmware looks for a program to start).
- **No real boot settings.** The firmware's settings are a temporary copy, thrown away afterwards.
- **No network.** The virtual machine has no network card.
- **The kernel can't reach a disk or a boot setting at all.** Its UEFI definitions (`efi.h`) leave out the services
  that write to disks (block I/O, file systems) and the one that changes boot settings (SetVariable). A test checks
  the kernel never names them.

`alankar build for bare metal` only makes the `.efi` file next to the program. Alankar never copies it to a disk,
a USB stick or a boot partition.

QEMU is a separate tool, used only to try programs and in the tests. Nothing from it is ever part of a program
Alankar builds. See [bare-metal-licences.md](bare-metal-licences.md) for the versions and licences, and
`alankar doctor` to check it is installed.

## What a bare-metal program can use

The core of the language works as it does on Windows. In the tests, every concept program that builds for bare metal
shows exactly what it shows on Windows, booted in QEMU (176 of them, plus two that differ on purpose).

That core is:

- maths: whole numbers, decimals, exact decimals, huge numbers, complex numbers and the maths functions
- text, lists, records, tables, sets, choices and patterns
- decisions, loops, taught sentences and `try`
- waiting, dates and the time (from the computer's clock)
- random numbers (the processor's own, `RDRAND`)
- `run these machine instructions:` (bare metal is an x86-64 computer, like Windows)
- `if building for bare metal:` and `if building for windows:`

Every sentence that needs an operating system is refused before anything is built, by its line, saying why:

| Uses | Why it needs an operating system |
|------|----------------------------------|
| files and folders, `remember` | Files are looked after by an operating system: it knows where each one is kept on a disk. Alankar OS never reads or writes a disk. |
| the internet, websites, the cloud, the AI | Reaching the internet needs a driver for the network card and the internet's rules (TCP/IP). |
| windows, pictures, games | They are drawn by an operating system's graphics system. Alankar OS shows text only. |
| other programs | Starting a program is an operating system's job: it loads it from a disk and keeps it apart from the others. |
| channels, `meanwhile`, `give each`, `for each ..., at the same time:` | They need threads that an operating system switches between at any moment. (`do these at the same time:` works: see below.) |
| the words typed after the program's name, settings | Nothing starts the program with them: the firmware starts it, with nothing at all. |
| C functions, Python | They come from a C library and from Python, which are built to run on an operating system. |
| the other pillars' libraries (speech, vision, music, ...) | They are built for Windows and its drivers. |

For example:

```
Line 1: 'write "x" to the file notes.txt'. This sentence uses files and folders, which needs an operating system, so
it can't be built for bare metal. Files are looked after by an operating system: it is what knows where each one is
kept on a disk. On bare metal there is none, and Alankar OS never reads or writes a disk. Leave it out of the
bare-metal program, or put it inside 'if building for windows:' so the bare-metal build skips it.
```

The check is an allowlist (`alankar/checker/bare_metal.py`). A sentence added to the language later is refused on
bare metal until someone has made sure it works there.

## Memory

At the start, Alankar OS takes 64 MB from the computer's firmware, and its memory manager (`memory.c`) hands out
every piece a program uses from it:

- **Pieces are given back and used again.** When a list or text grows, its piece grows in place if the memory after
  it is free; otherwise it moves to a bigger piece and the old one is given back.
- **Free pieces next to each other are joined into one**, so memory doesn't break up into pieces too small to use.
- **Finding a piece is quick.** Free pieces are kept in lists by size, so the manager doesn't look through them all.
- **Mistakes are caught.** Each piece in use carries a check mark, so memory given back twice, or something that
  was never a piece, stops the program saying so.
- **Running out stops the program, saying why:** "The program has used all of its memory (64 MB), so it can't go
  on."

```
show the free memory                  bytes free
show the used memory                  bytes handed out (headers included)
```

`the free memory` also works on a board (its own count). `the used memory` is Alankar OS's only. On Windows,
memory is Windows' to share among every program, so neither is available there.

The tests build `memory.c` for Windows too, and check it against a model through 20,000 random steps (hand out,
resize, give back), with every piece's contents checked and the whole row of pieces checked as they go.

## Steps at the same time: the scheduler

`do these at the same time:` works on bare metal. Alankar OS's scheduler (`tasks.c`) starts each of its steps as
a task with a stack of its own (256 KB), and the tasks take turns:

- **While a task waits** (`wait 1 second`), the others run. When they are all waiting, the computer rests until the
  first of them is due.
- **While a task waits for a key**, the others run.
- **After a task shows a line**, if it has had its turn (20 milliseconds), the next task runs. So a task that never
  waits still lets the others run.

```
to tick the clock for a number:
    for each second from 1 to number:
        show "  clock:   " joined with second joined with " seconds"
        wait 1 second
to count squares up to a number:
    for each n from 1 to number:
        show "  counter: " joined with n joined with " squared is " joined with n times n
        wait 0.35 seconds
do these at the same time:
    tick the clock for 3
    count squares up to 6
```

The tasks start in the order they are written, so a bare-metal program takes turns the same way every time. A
task only ever stops at those moments, never in the middle of a step, so the tasks need no locks. Switching saves
the registers the Microsoft x64 calling convention says a function must keep (rbx, rbp, rdi, rsi, r12 to r15 and
xmm6 to xmm15) on the task's own stack, and carries on from the other's. A problem in one task stops the program
once the others have finished, as on Windows.

Channels, `meanwhile` and `give each` are still refused: they need threads that can be switched between at any
moment. So is `for each ..., at the same time:`, which shares a list out among the processor's cores: Alankar OS
uses one core.

## No hidden helpers

On Windows, an Alankar program carries some helpers you never wrote. They are switched off on bare metal, so the
program is only what you wrote, standing on Alankar OS's small kernel:

- **No automatic memory handling.** On Windows, memory for text and lists is handed out from blocks a C library gives,
  one set for each thread. On bare metal every piece comes from the kernel's memory manager. Nothing goes looking for
  memory to give back while the program runs: a piece is given back only where the program's own steps let it go (a
  list that moves to a bigger piece gives back the old one).
- **No C library and no Windows.** The program is joined with nothing but the kernel: the `.efi` file imports nothing,
  and has no thread-local storage. A test checks both.
- **No output buffer, console set-up or stack guard.** What the program shows goes straight to the screen.

## How it is built

The program's code is the same LLVM IR as for Windows, made for the x86-64 UEFI computer. That computer calls
functions the way Windows does, and keeps programs in PE files. The kernel is joined in by Zig's copy of LLVM's
linker (`lld-link`), from the `ziglang` pip package that `alankar build for web` already uses. Nothing is downloaded
to build.

The kernel is in [alankar/bridges/bare_metal](../alankar/bridges/bare_metal):

| File | What it does |
|------|--------------|
| `efi.h` | The parts of the UEFI specification the kernel uses |
| `kernel.c` | Starting, the screen, the keyboard (keys and lines), the clock, random numbers, stopping with a problem, ending |
| `tasks.c` | The scheduler: steps at the same time, each with its own stack, taking turns |
| `memory.c` | The memory manager: 64 MB taken from the firmware at the start, handed out, given back and joined up |
| `libc.c` | Alankar's own versions of the few C functions the runtime uses. Decimals become exactly the same text as on Windows. |
| `maths.c` | The maths functions, from the processor's x87 instructions, which work in 80 bits |

The firmware's boot services stay as the kernel's drivers for the screen, the keyboard and the clock, the way an
operating system's loader uses them. Everything above them is Alankar OS's own.

## Limits

- **The screen shows text, in the firmware's standard font.** That font has the English alphabet, Western European
  letters (`café`, `£`), arrows, and lines and blocks for drawing boxes. Other letters, such as Hindi or Japanese, are
  shown as `?`.
- **Huge angles lose some precision.** The sine of an angle in the hundreds of thousands of radians is right to about
  1 part in 10^16 as an amount, not to the last digit. The processor places such an angle in its turn with a 66-bit pi.
- **Numbers typed in with more than 15 significant digits** are read to within a few parts in 10^16.

## The clock

The date and time come from the computer's clock (UEFI's GetTime). The virtual machine's clock is this computer's,
in local time, as Windows keeps a PC's clock, so a program shows the same time on bare metal as on Windows.

## Trying it

```
alankar run for bare metal hello.alk
```

A QEMU window opens. The firmware starts in about 2 seconds, then the program runs. Type in the window to answer it.
Close the window, or let the program end and press a key, to stop it.

The tests (`tests/test_bare_metal.py`) boot each program in QEMU with no window. What it shows comes back through the
virtual computer's serial port (the firmware sends what is on the screen there too). Keys are pressed, and pictures
of the screen taken, through QEMU's control channel (QMP). Without QEMU, those tests are skipped, saying so.

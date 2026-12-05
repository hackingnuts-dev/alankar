# Bare metal: what is used, and the licences

## What goes into a program built for bare metal

Only Alankar's own code: the program, and Alankar OS's kernel ([alankar/bridges/bare_metal](../alankar/bridges/bare_metal)),
which is Alankar's own C. Nothing from QEMU, OVMF, a C library or Windows is ever joined into it. A test checks the
`.efi` file imports nothing.

The kernel is compiled, and joined with the program, by Zig (the `ziglang` pip package, version 0.17.1, MIT licence),
which Alankar already uses to build for the web. Zig compiles the code and adds nothing of its own to it. The kernel
is compiled with `-ffreestanding` (no C library), with no stack protector or sanitizer. It is joined with the program
by `lld-link -nodefaultlib`, so no C library or compiler runtime is linked in.

## QEMU and OVMF: only for trying programs and for the tests

`alankar run for bare metal` and the tests start programs in a virtual machine. They use QEMU, which is installed
separately and never shipped with Alankar or with any program Alankar builds.

| Tool | Version | Licence | Where it comes from |
|------|---------|---------|---------------------|
| QEMU for Windows | 11.1.0 (installer `qemu-w64-setup-20260811.exe`, 206,615,928 bytes) | GPL-2.0 (QEMU's `COPYING`; some parts LGPL-2.1, BSD or MIT) | Stefan Weil's builds, [qemu.weilnetz.de/w64](https://qemu.weilnetz.de/w64/2026/), also on winget as `SoftwareFreedomConservancy.QEMU` |
| OVMF (EDK II UEFI firmware for x86-64) | the build that comes with QEMU 11.1.0: `share/edk2-x86_64-code.fd` (3,653,632 bytes) and `share/edk2-i386-vars.fd` (540,672 bytes, the settings' template) | BSD-2-Clause-Patent (two Xen folders are MIT), as QEMU's `share/edk2-licenses.txt` sets out | TianoCore's EDK II, built and shipped by QEMU |

The installer was checked against its published SHA-512 before it was run:

```
5bcf9eed634e8575a37b74f445af41a2fe4106da512d0c30c368301d4c105037fdfab40a5287367a28a957624cddebbc8c07e16c88ab6634f554cdf3d16bf543  qemu-w64-setup-20260811.exe
```

It asks for administrator rights, and installs to `C:\Program Files\qemu`. Alankar looks for QEMU there, then on
`PATH`, then in the folder named by `ALANKAR_QEMU`. `alankar doctor` checks it, and says how to install it if it's
missing:

```
winget install SoftwareFreedomConservancy.QEMU
```

### Why the GPL is fine here

QEMU's GPL covers QEMU itself. Alankar only starts it as a separate program, the same way a person would from a
terminal, and passes it a disk and some settings. Nothing from QEMU or OVMF is copied into Alankar, linked with it, or
put into the programs Alankar builds. A program built for bare metal runs the same on a real PC's own firmware, with no
QEMU anywhere.

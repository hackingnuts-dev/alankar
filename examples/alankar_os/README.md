# Alankar OS

The operating systems pillar's milestones: programs written in Alankar that run with no operating system under them.
Each one is a UEFI program that a PC's firmware starts directly. Here they only ever run in a virtual machine (QEMU,
with OVMF as its firmware): see [docs/bare-metal.md](../../docs/bare-metal.md).

```
alankar run for bare metal hello.alk         opens it in a QEMU window
alankar build for bare metal hello.alk       makes hello.efi
```

| Program | Milestone |
|---------|-----------|
| [hello.alk](hello.alk) | (a) It boots and writes "Hello from Alankar OS" on the screen. |
| [keyboard.alk](keyboard.alk) | (b) It reads the keyboard, and shows each key as it is pressed: letters as they are, Backspace rubs one out, Enter starts a new line, other keys by their names (`[up]`, `[f1]`). Escape stops it, and it asks for a name the usual way. |
| [memory.alk](memory.alk) | (c) Its memory manager: how much memory Alankar OS looks after, and how a list of 100,000 numbers grows while the old pieces are given back and used again. |
| [turns.alk](turns.alk) | (d) Two programs taking turns: a clock and a counter, each waiting between lines, started with `do these at the same time:`. Alankar OS's scheduler gives each its own stack and switches between them. |
| [shell.alk](shell.alk) | (e) A tiny command shell: `help`, `time`, `date`, `memory`, `echo ...`, `reboot` (restarts the computer) and `off` (switches it off). A command it doesn't know is answered in plain English. |

When a program ends, Alankar OS says so and waits for a key, then switches the virtual computer off.

`keyboard.alk` runs on Windows too (`alankar run keyboard.alk`). It uses the same three sentences there:

```
key is the next key pressed           waits for a key: "a", "A", "é", or a name: "enter", "backspace", "up", "f1", ...
show key without a new line           shows it, and stays on the line
rub out the last letter shown         takes back the letter before the cursor, as Backspace does
```

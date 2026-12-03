# The system and device pillar: two examples

Run both from Alankar's own folder, with its `.venv` activated.

## dashboard.alk: a live dashboard

    alankar run examples/system/dashboard.alk

A window that reads the computer once a second and shows:
- the processor, with a bar for each core;
- memory;
- each graphics card: usage, temperature, power, its memory, clock speed and what is holding it back;
- the drives, network and battery;
- every temperature Windows gives, and the ones it doesn't;
- the eight programs using the most memory.

It is about 100 lines and needs the games pillar (`alankar install games`) for its window.

## bottleneck.alk: what held the training back

    alankar run examples/system/bottleneck.alk

This runs the handwritten-digits example (`examples/handwritten_digits.alk`, which needs `alankar install ai`). Every
second while it trains, it reads the computer and writes down which part held it back. It writes to the screen and to
`bottleneck.log`. The parts it can name are:
- the graphics card (at 80% use or more);
- the whole processor;
- one thread of the processor;
- several threads;
- the drive;
- memory.

On this laptop (Intel Core Ultra 9 275HX, RTX 5090 Laptop GPU), training took about 4 seconds:

    second 1: graphics card 2%, training program 1.11 threads (processor 14% in all) ... -> the processor (one thread ...)
    second 2: graphics card 30%, training program 6.44 threads (processor 62% in all) ... -> the processor (several threads)
    second 3: graphics card 30%, training program 0.99 threads (processor 21% in all) ... -> the processor (one thread ...)
    second 4: graphics card 27%, training program 0.99 threads (processor 21% in all) ... -> the processor (one thread ...)
    Trained for about 4 seconds. Limited most of the time (3 of them) by the processor: one thread, the program's
    own steps between the graphics card's work.

**What limited it:** one processor thread, not the graphics card. The digits network is small, so each batch takes
the card only a moment. The card then waits for the program's one thread to hand it the next batch, and it never
got above 30% use. The second where several threads were busy was loading and preparing the 60,000 pictures. To use
more of the card, give it more work per step: larger batches, or a larger network.

## What this laptop gives

None of these readings needs administrator rights.

| Reading | Works? | Notes |
| --- | --- | --- |
| Processor usage, per core, speed | yes | 24 cores; base speed 2.7 GHz (P-cores) and 2.1 GHz (E-cores) |
| Memory | yes | 63.5 GB |
| Drives: free space, read and write speed | yes | drive C:, a Micron 2 TB SSD |
| Battery: charge, power, health | yes | 83.1 of 94.6 Wh, health 88% |
| Network speed | yes | Killer Wi-Fi 7 |
| Running programs, by memory and processor use | yes | |
| Graphics card: usage, temperature, memory, power, clocks | yes | NVIDIA's own library, which comes with the driver |
| Graphics card temperature | yes | about 44 C idle |
| Drive temperature | yes | about 36 C. Asking takes the drive about 22 ms |
| **Processor temperature** | **no** | Windows gives programs no processor temperature on this laptop: it has no ACPI thermal zones. Reading the processor's own sensors needs a kernel driver, installed with administrator rights. Alankar doesn't install one |
| **Battery temperature** | **no** | the battery keeps it to the laptop's own controller |
| **Fan speeds** | **no** | NVIDIA's library says the card's fan reading is "not supported". The firmware lists four fans but no speeds, and nothing Windows offers reads them |

Changes (power plan, power mode, program priority) need `allow hardware changes` as a program's first line. They are
always put back when the program ends, even if it fails or is killed. Alankar never touches voltages, firmware or fan
control.

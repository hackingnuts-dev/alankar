# Games speed test: Alankar and C++ raylib

Games speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11, NVIDIA GeForce RTX 5090 Laptop GPU/PCIe/SSE2: Coin Run, 960 by 540, 3000 frames uncapped (each standing for 1/60 s, the same keys pressed at the same frames); the fastest of 5 runs each.

|                                    | Alankar     | C++ raylib  | Alankar / C++ |
| ---                                | ---:        | ---:        | ---:          |
| Frame, mean                        |    0.401 ms |    0.400 ms |          1.00 |
| Frame, 99th percentile             |    1.286 ms |    1.317 ms |          0.98 |
| Work (the game's own steps), mean  |    0.006 ms |    0.011 ms |          0.56 |
| Work, 99th percentile              |    0.134 ms |    0.009 ms |         15.76 |
| Frames a second, uncapped          |        2491 |        2502 | |

At 60 frames a second (600 frames): Alankar 59.64 a second, the slowest frame 75.9 ms, 99% of frames within 17.0 ms; C++ 59.66 a second, the slowest 73.6 ms, 99% within 16.9 ms.

Frames: Alankar's take 1.00 times as long as C++'s (the target is within 1.10: met).
Both played exactly the same game (their last frames are the same picture, pixel for pixel).

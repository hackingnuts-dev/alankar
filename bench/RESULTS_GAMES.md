# Games speed test: Alankar and C++ raylib

Games speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11, NVIDIA GeForce RTX 5090 Laptop GPU/PCIe/SSE2: Coin Run, 960 by 540, 3000 frames uncapped (each standing for 1/60 s, the same keys pressed at the same frames); the fastest of 5 runs each.

|                                    | Alankar     | C++ raylib  | Alankar / C++ |
| ---                                | ---:        | ---:        | ---:          |
| Frame, mean                        |    0.347 ms |    0.350 ms |          0.99 |
| Frame, 99th percentile             |    0.741 ms |    0.730 ms |          1.01 |
| Work (the game's own steps), mean  |    0.006 ms |    0.011 ms |          0.56 |
| Work, 99th percentile              |    0.132 ms |    0.008 ms |         16.15 |
| Frames a second, uncapped          |        2879 |        2853 | |

At 60 frames a second (600 frames): Alankar 59.50 a second, the slowest frame 99.7 ms, 99% of frames within 16.8 ms; C++ 59.66 a second, the slowest 72.6 ms, 99% within 16.9 ms.

Frames: Alankar's take 0.99 times as long as C++'s (the target is within 1.10: met).
Both played exactly the same game (their last frames are the same picture, pixel for pixel).

# Media speed test: Alankar and C++ FFmpeg

Media speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: a video player, 10 seconds of 1920 by 1080 H.264 (30 pictures a second, 8 Mbit/s) with AAC sound, shown in a 1280 by 720 window; 300 frames uncapped, each standing for 1/30 s (so each decodes, converts and shows the next picture); the fastest of 5 runs each.

|                                        | Alankar     | C++ FFmpeg  | Alankar / C++ |
| ---                                    | ---:        | ---:        | ---:          |
| Frame, mean                            |    1.509 ms |    1.492 ms |          1.01 |
| Frame, 99th percentile                 |    2.071 ms |    2.275 ms |          0.91 |
| Work (decoding, converting, drawing)   |    1.308 ms |    1.290 ms |          1.01 |
| Work, 99th percentile                  |    1.956 ms |    2.115 ms |          0.93 |
| Pictures a second, uncapped            |         663 |         670 | |

At 60 frames a second (630 frames, the whole video): Alankar 59.66 a second, the slowest frame 71.3 ms, 99% of frames within 16.8 ms; C++ 59.67 a second, the slowest 69.2 ms, 99% within 16.8 ms.

Frames: Alankar's take 1.01 times as long as C++'s (the target is within 1.10: met).
Both showed exactly the same last picture, pixel for pixel.

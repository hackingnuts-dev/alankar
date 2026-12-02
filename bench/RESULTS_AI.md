# AI speed test: Alankar and C++ LibTorch

AI speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11, NVIDIA GeForce RTX 5090 Laptop GPU: the handwritten-digit reader (784, 128 and 10), 5 rounds of 60,000 digits, 64 at a time; the fastest of 7 runs each.

|                        | Alankar   | C++ LibTorch | Alankar / C++ |
| ---                    | ---:      | ---:         | ---:          |
| Training               |   3.608 s |      3.598 s |          1.00 |
| The whole run          |   4.253 s |      4.283 s |          0.99 |
| Accuracy (10,000 digits it never saw) | 97.50% | 97.50% | |

Training: Alankar takes 1.00 times as long as C++ (the target is within 1.10: met).
Both trained exactly the same network (the same accuracy, from the same starting weights).

Each program times its own training, from the first batch until the graphics card has finished the last;
"the whole run" also counts starting the program, waking the card and loading the digits.
Run with `alankar bench --ai` (after `alankar install ai`).

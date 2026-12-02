# AI speed test: Alankar and C++ LibTorch

AI speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11, NVIDIA GeForce RTX 5090 Laptop GPU: the handwritten-digit reader (784, 128 and 10), 5 rounds of 60,000 digits, 64 at a time; the fastest of 5 runs each.

|                        | Alankar   | C++ LibTorch | Alankar / C++ |
| ---                    | ---:      | ---:         | ---:          |
| Training               |   4.259 s |      4.311 s |          0.99 |
| The whole run          |   4.940 s |      5.020 s |          0.98 |
| Accuracy (10,000 digits it never saw) | 97.50% | 97.50% | |

Training: Alankar takes 0.99 times as long as C++ (the target is within 1.10: met).
Both trained exactly the same network (the same accuracy, from the same starting weights).

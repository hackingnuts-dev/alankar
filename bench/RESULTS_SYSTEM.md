# System speed test: Alankar and C++

System speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one reading of each kind costs, 200 of each kind, the fastest of 5 runs for each; C++ (cl /O2) calls the same Windows functions and NVIDIA's management library directly.

| Reading              | Alankar     | C++         | Alankar / C++ |
| ---                  | ---:        | ---:        | ---:          |
| processor            |   0.1630 ms |   0.1400 ms |          1.16 |
| memory               |   0.0005 ms |   0.0006 ms |          0.88 |
| drives               |   0.0706 ms |   0.1165 ms |          0.61 |
| battery              |   4.9576 ms |   5.0217 ms |          0.99 |
| network              |   0.0216 ms |   0.0278 ms |          0.78 |
| graphics card        |   0.0036 ms |   0.0037 ms |          0.99 |
| running programs     |   5.4160 ms |   5.8699 ms |          0.92 |
| temperatures         |  22.8677 ms |  23.0995 ms |          0.99 |
| one of each          |   33.501 ms |   34.280 ms |          0.98 |

One of every reading takes Alankar 0.98 times as long as C++ (the target is within 1.10: met).
Both read the same computer: the same threads, memory, drives, graphics cards and temperatures (24, 63.4577178955078, 1, 1, 4).

Measured on battery power, so the processor-heavy readings are slower than when plugged in (one of each took
30.7 ms plugged in, 0.99 times as long as C++). Both programs were built in bench/build/system, inside the project;
an earlier run that built them in the temporary folder was stopped by Microsoft Defender
(Trojan:Win32/Bearfoos.A!ml, a machine-learning guess, being reported to Microsoft as a false positive).

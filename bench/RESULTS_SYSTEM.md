# System speed test: Alankar and C++

System speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one reading of each kind costs, 200 of each kind, the fastest of 5 runs for each; C++ (cl /O2) calls the same Windows functions and NVIDIA's management library directly.

| Reading              | Alankar     | C++         | Alankar / C++ |
| ---                  | ---:        | ---:        | ---:          |
| processor            |   0.0532 ms |   0.0484 ms |          1.10 |
| memory               |   0.0003 ms |   0.0003 ms |          1.15 |
| drives               |   0.0573 ms |   0.0562 ms |          1.02 |
| battery              |   4.6759 ms |   4.6795 ms |          1.00 |
| network              |   0.0207 ms |   0.0208 ms |          1.00 |
| graphics card        |   0.0034 ms |   0.0034 ms |          0.99 |
| running programs     |   3.4860 ms |   3.6379 ms |          0.96 |
| temperatures         |  22.4176 ms |  22.4449 ms |          1.00 |
| one of each          |   30.714 ms |   30.891 ms |          0.99 |

One of every reading takes Alankar 0.99 times as long as C++ (the target is within 1.10: met).
Both read the same computer: the same threads, memory, drives, graphics cards and temperatures (24, 63.4577178955078, 1, 1, 4).

Timed with the programs built from bench/system.alk and bench/system.cpp in the repository's scratch folder: the
run of `alankar bench --system` on this laptop was stopped by Microsoft Defender, which took the freshly built
Alankar program in the temporary folder for unwanted software (Trojan:Win32/Bearfoos.A!ml, a machine-learning guess).

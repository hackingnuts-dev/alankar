# Automation speed test: Alankar and C++

Automation speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with files and windows costs, the fastest of 3 runs for each. The work is done by Alankar's own C (with Windows' UI Automation), so C++ (cl /O2) calls the same C functions with the same values: the difference is what the Alankar language adds around the work.

| Work                           | Alankar      | C++          | Alankar / C++ |
| ---                            | ---:         | ---:         | ---:          |
| plan 1,000 moves, show, no     |   114.502 ms |   115.887 ms |          0.99 |
| tidy 1,000 files and undo      |   486.064 ms |   500.337 ms |          0.97 |
| read a box in a window         |    20.699 ms |    20.557 ms |          1.01 |
| fill in two boxes              |    92.370 ms |    92.155 ms |          1.00 |
| one of each                    |   713.635 ms |   728.936 ms |          0.98 |

One of every kind takes Alankar 0.98 times as long as C++ (the target is within 1.10: met).

Both did the same: every one of the 1,000 files was back where it was after each undo, the box read held 42.50, and the box filled in held Pune.

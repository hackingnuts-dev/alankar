# Time and scheduling speed test: Alankar and C++

Time and scheduling speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with calendars and dates costs, the fastest of 5 runs for each. Calendars are read and written by Alankar's own C, so C++ (cl /O2) calls the same C functions with the same values: the difference is what the Alankar language adds around the work.

| Work                           | Alankar      | C++          | Alankar / C++ |
| ---                            | ---:         | ---:         | ---:          |
| make and save 500 appointments |     5.397 ms |     5.065 ms |          1.07 |
| read a calendar as written     |     0.999 ms |     1.196 ms |          0.84 |
| work out a year's appointments |     1.169 ms |     1.335 ms |          0.88 |
| find 4,800 days of months      |     0.103 ms |     0.087 ms |          1.18 |
| one of each                    |     7.667 ms |     7.683 ms |          1.00 |

One of every kind takes Alankar 1.00 times as long as C++ (the target is within 1.10: met).

Both made the same: 500 appointments as written, 1197 in the year with repeats worked out, and 22690 days in all from each month's third Monday to its last Friday.

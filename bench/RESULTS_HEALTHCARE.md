# Healthcare speed test: Alankar and C++

Healthcare speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with heart signals costs, the fastest of 5 runs for each; C++ (cl /O2) uses the same methods. (An educational tool, not a medical device.)

| Work                   | Alankar      | C++          | Alankar / C++ |
| ---                    | ---:         | ---:         | ---:          |
| read half an hour      |     4.308 ms |     5.680 ms |          0.76 |
| make up half an hour   |     8.490 ms |     8.776 ms |          0.97 |
| find its beats         |    24.050 ms |    23.524 ms |          1.02 |
| one of each            |    36.848 ms |    37.979 ms |          0.97 |

One of every kind takes Alankar 0.97 times as long as C++ (the target is within 1.10: met).
Both found the same in record 119: 1988 beats (1987 marked), 451 of them looking irregular (the first at 1.4 seconds: early, an unusual shape and wide), a heart rate of 66.5 beats a minute; and 360 irregular beats in the made up half hour.

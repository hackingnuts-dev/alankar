# Images and vision speed test: Alankar and C++

Images and vision speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with pictures costs, the fastest of 5 runs for each; C++ (cl /O2) uses the same methods, libraries and models.

| Work                   | Alankar      | C++          | Alankar / C++ |
| ---                    | ---:         | ---:         | ---:          |
| read a JPEG            |     4.199 ms |     5.104 ms |          0.82 |
| edit a copy            |    41.401 ms |    39.812 ms |          1.04 |
| save a JPEG            |     8.660 ms |     7.387 ms |          1.17 |
| find the faces         |    11.142 ms |     8.004 ms |          1.39 |
| find the things        |    26.712 ms |    27.420 ms |          0.97 |
| read the text          |    23.227 ms |    24.113 ms |          0.96 |
| one of each            |   115.340 ms |   111.840 ms |          1.03 |

One of every kind takes Alankar 1.03 times as long as C++ (the target is within 1.10: met).
Both found the same: a 960 by 881 photo, edited to 637 by 622 (the same pixels); 7 faces; 3 things, the surest a dog (0.876); the sign reads "OPEN 24 HOURS / Tea and Coffee".

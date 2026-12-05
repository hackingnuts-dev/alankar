# Cloud speed test: Alankar and C++

Cloud speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work in the cloud costs, the fastest of 5 runs for each, against a fake AWS on this computer (so the internet doesn't count). The work is done by Alankar's own C, so C++ (cl /O2) calls the same C functions with the same values: the difference is what the Alankar language adds around the work.

| Work                           | Alankar      | C++          | Alankar / C++ |
| ---                            | ---:         | ---:         | ---:          |
| put a file in the cloud        |     1.160 ms |     1.070 ms |          1.08 |
| list the cloud files           |     0.574 ms |     0.593 ms |          0.97 |
| fetch a cloud file             |     0.468 ms |     0.488 ms |          0.96 |
| run a cloud function           |    42.968 ms |    42.479 ms |          1.01 |
| list everything made           |     1.722 ms |     1.719 ms |          1.00 |
| one of each                    |    46.893 ms |    46.348 ms |          1.01 |

One of every kind takes Alankar 1.01 times as long as C++ (the target is within 1.10: met).

Both found the same: 1 cloud file listed, 2239 bytes fetched, 321 words counted in the cloud, and 2 things made in all, then cleaned up.

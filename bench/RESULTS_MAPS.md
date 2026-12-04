# Maps and location speed test: Alankar and C++

Maps and location speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with places and routes costs, the fastest of 3 runs for each. The work is done by Alankar's own C, so C++ (cl /O2) calls the same C functions with the same values and the same map data: the difference is what the Alankar language adds around the work.

| Work                           | Alankar      | C++          | Alankar / C++ |
| ---                            | ---:         | ---:         | ---:          |
| find 10 towns by name          |     2.246 ms |     2.221 ms |          1.01 |
| 100,000 distances              |    18.756 ms |    18.308 ms |          1.02 |
| five routes by road            |    11.838 ms |    12.005 ms |          0.99 |
| save a route as GPX, read it   |     5.391 ms |     5.448 ms |          0.99 |
| draw a map as a picture        |    33.918 ms |    33.848 ms |          1.00 |
| one of each                    |    72.150 ms |    71.830 ms |          1.00 |

One of every kind takes Alankar 1.00 times as long as C++ (the target is within 1.10: met).

Both found the same: the towns' latitudes add up to 8069.8184, the mean distance between them is 5420.346 km, the five routes are 7805 km by road in all, and Paris to Berlin read back from GPX has 438 points and 1044.388 km.

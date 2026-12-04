# Robotics speed test: Alankar and C++

Robotics speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of a robot program's work costs, in the simulator, the fastest of 10 runs for each; C++ (cl /O2) calls the same robot core and simulator directly.

| Work                   | Alankar      | C++          | Alankar / C++ |
| ---                    | ---:         | ---:         | ---:          |
| find a ball (camera)   |     3.662 ms |     3.663 ms |          1.00 |
| follow a line 10 s     |     2.493 ms |     2.439 ms |          1.02 |
| drive a square         |     4.183 ms |     4.118 ms |          1.02 |
| one of each            |    10.338 ms |    10.220 ms |          1.01 |

One of every kind takes Alankar 1.01 times as long as C++ (the target is within 1.10: met).
Both found the red ball 9.63 degrees to the right, followed the line to -1.341, 0.133 metres and ended the squares at -1.336, 0.126 metres, facing -41.61 degrees.

# Sound and music speed test: Alankar and C++

Sound and music speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with music costs, the fastest of 3 runs for each. The work is done by Alankar's own C, so C++ (cl /O2) calls the same C functions with the same values: the difference is what the Alankar language adds around the work.

| Work                           | Alankar      | C++          | Alankar / C++ |
| ---                            | ---:         | ---:         | ---:          |
| make 200 short notes           |   158.879 ms |   156.042 ms |          1.02 |
| make a tune, fade it out       |    29.900 ms |    29.572 ms |          1.01 |
| find a note's pitch            |    30.757 ms |    30.617 ms |          1.00 |
| hear a tune's 64 notes         |   506.321 ms |   507.994 ms |          1.00 |
| find a rhythm's tempo          |     0.287 ms |     0.279 ms |          1.03 |
| one of each                    |   726.144 ms |   724.503 ms |          1.00 |

One of every kind takes Alankar 1.00 times as long as C++ (the target is within 1.10: met).

Both made and heard the same: 50 seconds of notes, the pitch A4 440.06 hertz, 64 notes heard in the tune, and a tempo of 100 beats a minute.

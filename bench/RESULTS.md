# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2; Alankar: LLVM level 3.

| Task | C++ | Alankar | Difference |
| --- | ---: | ---: | --- |
| Sorting a million numbers | 0.073 s | 0.096 s | 1.31x slower (+31%) |
| Multiplying matrices (500 x 500) | 0.090 s | 0.104 s | 1.16x slower (+16%) |
| Finding primes (below 2 million) | 0.194 s | 0.189 s | 1.02x faster (-2%) |
| Simulating planets (5 million steps) | 0.168 s | 0.175 s | 1.04x slower (+4%) |
| Processing text | 0.057 s | 0.060 s | 1.06x slower (+6%) |
| Reading and writing files | 0.039 s | 0.027 s | 1.47x faster (-32%) |


Within the plan's 10% target: 4 of 6 tasks. Overall (geometric mean): Alankar takes 1.02x as long as C++.

# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2; Alankar: LLVM level 3.

| Task | C++ | Alankar | Difference |
| --- | ---: | ---: | --- |
| Sorting a million numbers | 0.072 s | 0.095 s | 1.32x slower (+32%) |
| Multiplying matrices (500 x 500) | 0.087 s | 0.102 s | 1.18x slower (+18%) |
| Finding primes (below 2 million) | 0.192 s | 0.189 s | 1.02x faster (-2%) |
| Simulating planets (5 million steps) | 0.167 s | 0.152 s | 1.09x faster (-9%) |
| Processing text | 0.058 s | 0.060 s | 1.03x slower (+3%) |
| Reading and writing files | 0.037 s | 13.845 s | 373.15x slower (+37215%) |


Within the plan's 10% target: 3 of 6 tasks. Overall (geometric mean): Alankar takes 2.85x as long as C++.

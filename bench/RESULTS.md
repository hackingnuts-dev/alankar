# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2; Alankar: LLVM level 3.

| Task | C++ | Alankar | Difference |
| --- | ---: | ---: | --- |
| Sorting a million numbers | 0.072 s | 0.096 s | 1.33x slower (+33%) |
| Multiplying matrices (500 x 500) | 0.092 s | 0.102 s | 1.11x slower (+11%) |
| Finding primes (below 2 million) | 0.192 s | 0.189 s | 1.02x faster (-2%) |
| Simulating planets (5 million steps) | 0.167 s | 0.153 s | 1.09x faster (-8%) |
| Processing text | 0.058 s | 0.060 s | 1.05x slower (+5%) |
| Reading and writing files | 0.038 s | 0.027 s | 1.43x faster (-30%) |


Within the plan's 10% target: 4 of 6 tasks. Overall (geometric mean): Alankar takes 1.00x as long as C++.

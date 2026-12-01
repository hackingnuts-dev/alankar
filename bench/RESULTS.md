# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2; Alankar: LLVM level 3.

| Task | C++ | Alankar | Difference |
| --- | ---: | ---: | --- |
| Sorting a million numbers | 0.072 s | 0.095 s | 1.33x slower (+33%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.027 s | 1.78x faster (-44%) |
| Finding primes (below 2 million) | 0.190 s | 0.187 s | 1.02x faster (-2%) |
| Simulating planets (5 million steps) | 0.166 s | 0.175 s | 1.05x slower (+5%) |
| Processing text | 0.056 s | 0.059 s | 1.04x slower (+4%) |
| Reading and writing files | 0.039 s | 0.026 s | 1.48x faster (-32%) |


Within the plan's 10% target: 5 of 6 tasks. Overall (geometric mean): Alankar takes 0.90x as long as C++.

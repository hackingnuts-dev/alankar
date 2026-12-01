# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2; Alankar: LLVM level 3.

| Task | C++ | Alankar | Difference |
| --- | ---: | ---: | --- |
| Sorting a million numbers | 0.076 s | 0.049 s | 1.55x faster (-36%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.029 s | 1.68x faster (-40%) |
| Finding primes (below 2 million) | 0.193 s | 0.188 s | 1.03x faster (-3%) |
| Simulating planets (5 million steps) | 0.166 s | 0.175 s | 1.05x slower (+5%) |
| Processing text | 0.063 s | 0.061 s | 1.02x faster (-2%) |
| Reading and writing files | 0.041 s | 0.027 s | 1.54x faster (-35%) |


Within the plan's 10% target: 6 of 6 tasks. Overall (geometric mean): Alankar takes 0.79x as long as C++.

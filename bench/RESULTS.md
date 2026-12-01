# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, for any x86-64.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.073 s | 0.026 s | 0.044 s | 1.66x faster (-40%) | 1.66x slower (+66%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.022 s | 0.028 s | 1.72x faster (-42%) | 1.28x slower (+28%) |
| Finding primes (below 2 million) | 0.188 s | 0.114 s | 0.115 s | 1.64x faster (-39%) | 1.00x slower (+0%) |
| Simulating planets (5 million steps) | 0.166 s | 0.156 s | 0.174 s | 1.05x slower (+5%) | 1.12x slower (+12%) |
| Processing text | 0.056 s | 0.039 s | 0.059 s | 1.06x slower (+6%) | 1.52x slower (+52%) |
| Reading and writing files | 0.037 s | 0.019 s | 0.026 s | 1.45x faster (-31%) | 1.38x slower (+38%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.74x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 1 of 6 tasks; overall (geometric mean) Alankar takes 1.31x as long.

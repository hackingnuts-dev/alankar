# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, for any x86-64.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.072 s | 0.026 s | 0.026 s | 2.76x faster (-64%) | 1.00x faster (-0%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.021 s | 0.027 s | 1.79x faster (-44%) | 1.28x slower (+28%) |
| Finding primes (below 2 million) | 0.187 s | 0.112 s | 0.112 s | 1.67x faster (-40%) | 1.01x slower (+1%) |
| Simulating planets (5 million steps) | 0.165 s | 0.152 s | 0.178 s | 1.08x slower (+8%) | 1.17x slower (+17%) |
| Processing text | 0.054 s | 0.038 s | 0.042 s | 1.28x faster (-22%) | 1.09x slower (+9%) |
| Reading and writing files | 0.036 s | 0.018 s | 0.016 s | 2.22x faster (-55%) | 1.13x faster (-12%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.60x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 4 of 6 tasks; overall (geometric mean) Alankar takes 1.06x as long.

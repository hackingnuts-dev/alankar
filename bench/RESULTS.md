# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, for any x86-64.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.071 s | 0.026 s | 0.026 s | 2.68x faster (-63%) | 1.02x slower (+2%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.020 s | 0.027 s | 1.81x faster (-45%) | 1.32x slower (+32%) |
| Finding primes (below 2 million) | 0.188 s | 0.112 s | 0.112 s | 1.67x faster (-40%) | 1.00x slower (+0%) |
| Simulating planets (5 million steps) | 0.166 s | 0.152 s | 0.167 s | 1.01x slower (+1%) | 1.10x slower (+10%) |
| Processing text | 0.055 s | 0.039 s | 0.037 s | 1.49x faster (-33%) | 1.05x faster (-5%) |
| Reading and writing files | 0.039 s | 0.018 s | 0.017 s | 2.22x faster (-55%) | 1.05x faster (-5%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.58x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 5 of 6 tasks; overall (geometric mean) Alankar takes 1.05x as long.

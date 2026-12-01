# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, for any x86-64.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.070 s | 0.026 s | 0.027 s | 2.62x faster (-62%) | 1.03x slower (+3%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.021 s | 0.029 s | 1.67x faster (-40%) | 1.38x slower (+38%) |
| Finding primes (below 2 million) | 0.189 s | 0.112 s | 0.112 s | 1.69x faster (-41%) | 1.00x faster (-0%) |
| Simulating planets (5 million steps) | 0.166 s | 0.153 s | 0.174 s | 1.05x slower (+5%) | 1.13x slower (+13%) |
| Processing text | 0.055 s | 0.038 s | 0.059 s | 1.06x slower (+6%) | 1.54x slower (+54%) |
| Reading and writing files | 0.037 s | 0.018 s | 0.025 s | 1.50x faster (-33%) | 1.37x slower (+37%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.68x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 2 of 6 tasks; overall (geometric mean) Alankar takes 1.23x as long.
